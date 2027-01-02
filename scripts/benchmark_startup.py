"""Pair fresh-process CLI costs and topic state across two source checkouts.

Run with the same locked interpreter for both arms. OS caches remain warm;
this is a small synthetic workload, not a full-session or scaling benchmark.
"""

import argparse
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import distributions
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any

WORKER = """
import json, resource, runpy, sys
receipt = sys.argv.pop(1)
try:
    runpy.run_module('geistfabrik.cli', run_name='__main__')
finally:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    with open(receipt, 'w') as stream:
        json.dump({'cpu_seconds': usage.ru_utime + usage.ru_stime,
                   'peak_rss_kib': usage.ru_maxrss,
                   'package_path': sys.modules['geistfabrik'].__file__,
                   'neural_imports': [name for name in
                       ['torch', 'sentence_transformers', 'transformers']
                       if name in sys.modules]}, stream)
"""
TABLES = (
    "notes",
    "links",
    "tags",
    "topics",
    "note_topics",
    "note_topic_state",
    "topic_source_identity",
    "topic_source_errors",
)
THREADS = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "TOKENIZERS_PARALLELISM": "false",
}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _state(vault: Path) -> dict[str, Any]:
    with sqlite3.connect(vault / "_geistfabrik/vault.db") as db:
        tables = [
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ]
        # All topic decisions, evidence, notes, links and authored tags must agree.
        # Lexical observations use the real wall clock: compare their work counts only.
        return {
            # The stat fingerprint includes inode/ctime and differs between copies.
            "rows": {
                table: sorted(
                    db.execute(
                        "SELECT path,title,content,created,modified,file_mtime,"
                        "is_virtual,source_file,entry_date "
                        "FROM notes"
                        if table == "notes"
                        else f'SELECT * FROM "{table}"'
                    ).fetchall(),
                    key=repr,
                )
                for table in TABLES
            },
            "counts": {
                table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                for table in tables
            },
        }


def _run(root: Path, work: Path, *args: str) -> tuple[dict[str, Any], str]:
    receipt = work / "receipt.json"
    receipt.unlink(missing_ok=True)
    env = {
        **os.environ,
        **THREADS,
        "PYTHONPATH": str(root / "src"),
        "GEISTFABRIK_OFFLINE": "1",
        "TZ": "UTC",
        "PYTHONHASHSEED": "0",
    }
    start = perf_counter()
    result = subprocess.run(
        [sys.executable, "-c", WORKER, str(receipt), *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    elapsed = perf_counter() - start
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(f"{args}: exit {result.returncode}: {result.stderr}")
    metrics = json.loads(receipt.read_text())
    if Path(metrics.pop("package_path")).resolve() != root / "src/geistfabrik/__init__.py":
        raise AssertionError("Worker imported the wrong source checkout")
    return {"wall_seconds": elapsed, **metrics, "exit_code": result.returncode}, result.stdout


def _assert_equivalent(reference: dict[str, Any], candidate: dict[str, Any]) -> None:
    if reference != candidate:
        raise AssertionError("CLI output, source contents or persisted topic state differs")


def benchmark(reference: Path, candidate: Path, pairs: int, notes: int) -> dict[str, Any]:
    samples = []
    for pair in range(pairs):
        with TemporaryDirectory(prefix="gf-startup-") as directory:
            work = Path(directory)
            arms = [("reference", reference), ("candidate", candidate)]
            if pair % 2:
                arms.reverse()
            captures: dict[str, dict[str, Any]] = {}
            for arm, root in arms:
                vault = work / arm
                vault.mkdir()
                for number in range(notes):
                    path = vault / f"group-{number % 3}" / f"note-{number:04}.md"
                    path.parent.mkdir(exist_ok=True)
                    path.write_text(
                        "---\ntags: [authored]\ncreated: 2024-01-31\nmodified: 2024-01-31\n---\n"
                        f"# Distributed systems {number}\n\n"
                        "Distributed systems use consensus and replication. "
                        "Consensus protects consistency. Replication supports availability.\n"
                    )
                    os.utime(path, (1706702400, 1706702400))
                outputs = {}
                for phase in ("help", "fresh_topics", "repeat_topics", "edited_topics"):
                    if phase == "edited_topics":
                        note = vault / "group-0/note-0000.md"
                        note.write_text(
                            "---\ncreated: 2024-01-31\nmodified: 2024-02-01\n---\n"
                            "# Chocolate cake\n\nChocolate cake needs cocoa.\n"
                        )
                        os.utime(note, (1706788800, 1706788800))
                    expected_sources = {
                        str(path.relative_to(vault)): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in vault.glob("group-*/*.md")
                    }
                    args = ("--help",) if phase == "help" else ("topics", str(vault), "--json")
                    metrics, stdout = _run(root, work, *args)
                    capture: dict[str, Any] = {"stdout": stdout}
                    if phase != "help":
                        report = json.loads(stdout)
                        if (
                            not report["complete"]
                            or report["eligible_notes"] != notes
                            or not report["topics"]
                        ):
                            raise AssertionError("Expected a complete positive topic workload")
                        capture["state"] = _state(vault)
                        capture["sources"] = {
                            str(path.relative_to(vault)): hashlib.sha256(
                                path.read_bytes()
                            ).hexdigest()
                            for path in vault.glob("group-*/*.md")
                        }
                        if capture["sources"] != expected_sources:
                            raise AssertionError("CLI changed source note bytes")
                    outputs[phase] = capture
                    samples.append(
                        {
                            "pair": pair + 1,
                            "arm": arm,
                            "phase": phase,
                            "evidence_sha256": _digest(capture),
                            **metrics,
                        }
                    )
                captures[arm] = outputs
            _assert_equivalent(captures["reference"], captures["candidate"])
    summary = {}
    for phase in ("help", "fresh_topics", "repeat_topics", "edited_topics"):
        rows = {}
        for arm in ("reference", "candidate"):
            times = [
                row["wall_seconds"]
                for row in samples
                if row["phase"] == phase and row["arm"] == arm
            ]
            rows[arm] = {
                "median_seconds": median(times),
                "min_seconds": min(times),
                "max_seconds": max(times),
            }
        rows["speedup"] = rows["reference"]["median_seconds"] / rows["candidate"]["median_seconds"]
        summary[phase] = rows
    return {"summary": summary, "samples": samples}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--pairs", type=int, default=3)
    parser.add_argument("--notes", type=int, default=32)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.pairs < 1 or args.notes < 1:
        parser.error("pairs and notes must be positive")
    if platform.system() != "Linux":
        parser.error("peak RSS units in this runner require Linux")
    result = benchmark(args.reference.resolve(), args.candidate.resolve(), args.pairs, args.notes)
    cpu_quota = Path("/sys/fs/cgroup/cpu.max")
    cpu_info = Path("/proc/cpuinfo").read_text()
    result["environment"] = {
        "completed_at_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "thread_limits": THREADS,
        "notes": args.notes,
        "pairs": args.pairs,
        "os_page_cache": "not cleared",
        "installed_packages": {dist.metadata["Name"]: dist.version for dist in distributions()},
        "cpu_quota": cpu_quota.read_text().strip() if cpu_quota.is_file() else "unknown",
        "cpu_model": next(
            (
                line.split(":", 1)[1].strip()
                for line in cpu_info.splitlines()
                if line.startswith("model name")
            ),
            "unknown",
        ),
        "affinity_cpu_count": len(os.sched_getaffinity(0)),
    }
    result["sources"] = {}
    for arm, root in (("reference", args.reference), ("candidate", args.candidate)):
        result["sources"][arm] = {
            "revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
            "files": {
                str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((root / "src/geistfabrik").rglob("*.py"))
            },
            "lock_sha256": hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest(),
        }
    result["runner_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
