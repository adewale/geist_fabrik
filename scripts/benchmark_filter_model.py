"""Compare real invocations, encode batches and complete SQLite state across checkouts.

Inputs are shared, immutable hard links so filesystem cache identities agree too.
Each invocation runs in a fresh process with a fixed observation clock. No encoder,
filter, selection or storage implementation is replaced.
"""

import argparse
import copy
import gzip
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import distributions
from pathlib import Path
from statistics import median
from time import perf_counter

CASES = (
    ("cold-write", "2024-01-31", ("--write",)),
    ("warm-preview", "2024-01-31", ()),
    ("cached-source", "2024-01-31", ("--geists", "cache_overlap_probe")),
    ("edit-write", "2024-02-01", ("--write",)),
    ("history-preview", "2024-02-02", ()),
    ("unfiltered", "2024-02-02", ("--no-filter",)),
)
PROBE = """from geistfabrik import Suggestion

def suggest(vault):
    notes = sorted(vault.notes(), key=lambda note: note.path)
    note = next(note for note in notes if note.path == "group-1/note-0001.md")
    return [
        Suggestion(text=note.content, notes=[note.link_text], geist_id="cache_overlap_probe"),
        Suggestion(text=note.content, notes=[note.link_text], geist_id="cache_overlap_probe"),
        Suggestion(text="What would change if this topic were studied through a different craft?",
                   notes=[note.link_text], geist_id="cache_overlap_probe"),
    ]
"""


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def database_state(path):
    """Keep every persistent table, column, row and BLOB, including stat fingerprints."""
    with sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True) as db:
        schema = db.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name"
        ).fetchall()
        tables = [
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ]
        state = {
            "schema": schema,
            "user_version": db.execute("PRAGMA user_version").fetchone()[0],
            "tables": {},
        }
        for table in tables:
            rows = db.execute(f'SELECT * FROM "{table}"').fetchall()
            encoded = [
                [{"blob": value.hex()} if isinstance(value, bytes) else value for value in row]
                for row in rows
            ]
            state["tables"][table] = {
                "columns": [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')],
                "rows": sorted(encoded, key=lambda row: json.dumps(row, sort_keys=True)),
            }
        return state


def assert_equivalent(reference, candidate):
    for field in (
        "stdout",
        "raw",
        "filtered",
        "selected",
        "filter_report",
        "outcomes",
        "encode_calls",
        "compute_calls",
        "tensor_batches",
        "owner_cache",
        "owner_model_loaded",
        "database",
        "database_file_sha256",
        "files",
        "config",
    ):
        if reference[field] != candidate[field]:
            raise AssertionError(f"Mismatch in {field}")


def worker(checkout, vault, case_index, output):
    import io
    import resource
    from contextlib import ExitStack, redirect_stderr, redirect_stdout
    from dataclasses import asdict
    from datetime import datetime
    from importlib import import_module
    from unittest.mock import patch

    import numpy as np

    import geistfabrik
    from geistfabrik import embeddings
    from geistfabrik.cli import create_parser
    from geistfabrik.commands.initialize import InitCommand
    from geistfabrik.commands.invoke import InvokeCommand
    from geistfabrik.default_geists import DEFAULT_CODE_GEISTS, DEFAULT_TRACERY_GEISTS

    if Path(geistfabrik.__file__).resolve() != checkout / "src/geistfabrik/__init__.py":
        raise AssertionError("Imported the wrong checkout")
    name, day, options = CASES[case_index]
    observed = datetime.fromisoformat(day + "T12:00:00+00:00")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return observed.astimezone(tz) if tz else observed.replace(tzinfo=None)

    phase = "setup"
    record = {
        "encode_calls": [],
        "compute_calls": [],
        "tensor_batches": [],
        "loads": [],
        "case": name,
    }
    real_constructor = embeddings.SentenceTransformer
    real_compute = embeddings.EmbeddingComputer.compute_batch_semantic
    real_encode = real_constructor.encode
    real_forward = real_constructor.forward

    def cache_stats(computer):
        cache = computer.text_cache
        return [cache.hits, cache.misses, cache.retained_bytes, cache.max_bytes]

    def array_receipt(value):
        array = np.asarray(value)
        return {
            "shape": list(array.shape),
            "dtype": str(array.dtype),
            "sha256": hashlib.sha256(array.tobytes()).hexdigest(),
        }

    def load_model(*args, **kwargs):
        tick = perf_counter()
        model = real_constructor(*args, **kwargs)
        if not isinstance(model, real_constructor):
            raise AssertionError("Real inference required")
        model_path = Path(model.tokenizer.name_or_path).resolve()
        if model_path != checkout / "models/all-MiniLM-L6-v2":
            raise AssertionError(f"Unexpected model source: {model_path}")
        record["loads"].append(
            {
                "phase": phase,
                "seconds": perf_counter() - tick,
                "path": str(model_path),
                "device": str(model.device),
            }
        )
        return model

    # Observe class methods without retaining bound methods/models in closures.
    def forward(model, features, *forward_args, **forward_options):
        record["tensor_batches"].append(
            {
                "phase": phase,
                "features": {
                    key: array_receipt(value.detach().cpu().numpy())
                    for key, value in features.items()
                },
            }
        )
        return real_forward(model, features, *forward_args, **forward_options)

    def encode(model, texts, **encode_options):
        value = real_encode(model, texts, **encode_options)
        record["encode_calls"].append(
            {"phase": phase, "texts": texts, "options": encode_options, **array_receipt(value)}
        )
        return value

    def compute(computer, texts, batch_size=32):
        before = cache_stats(computer)
        value = real_compute(computer, texts, batch_size=batch_size)
        record["compute_calls"].append(
            {
                "phase": phase,
                "texts": list(texts),
                "batch_size": batch_size,
                "before": before,
                "after": cache_stats(computer),
                **array_receipt(value),
            }
        )
        return value

    class ObservedInvoke(InvokeCommand):
        def setup_execution_context(self, *args):
            nonlocal phase
            phase = "session"
            return super().setup_execution_context(*args)

        def _execute_geists(self, *args):
            nonlocal phase
            phase = "geists"
            value = super()._execute_geists(*args)
            if value is None:
                raise AssertionError("Geist execution did not complete")
            record["raw"] = asdict(value)
            events = args[1].get_execution_log()
            outcomes = [
                (row["geist_id"], row["status"])
                for row in events
                if row["status"] in {"success", "error", "skipped", "load_error"}
            ]
            expected = (
                {"cache_overlap_probe"}
                if name == "cached-source"
                else {*DEFAULT_CODE_GEISTS, *DEFAULT_TRACERY_GEISTS, "cache_overlap_probe"}
            )
            if (
                len(outcomes) != len(expected)
                or {geist for geist, _ in outcomes} != expected
                or any(status != "success" for _, status in outcomes)
            ):
                raise AssertionError(f"Incomplete or failed generators: {outcomes}")
            record["outcomes"] = outcomes
            return value

        def _filter_suggestions(self, *args):
            nonlocal phase
            phase = "filter"
            before = cache_stats(self._session.computer)
            record["owner_model_loaded"] = self._session.computer._model is not None
            tick = perf_counter()
            value, report = super()._filter_suggestions(*args)
            record["filter_seconds"] = perf_counter() - tick
            record["filtered"] = [asdict(row) for row in value]
            record["filter_report"] = asdict(report) if report else None
            record["owner_cache"] = [before, cache_stats(self._session.computer)]
            if record["owner_cache"][0] != record["owner_cache"][1]:
                raise AssertionError("Filtering changed the source text cache")
            return value, report

        def _select_final_suggestions(self, *args):
            value = super()._select_final_suggestions(*args)
            record["selected"] = [asdict(row) for row in value]
            return value

    with ExitStack() as stack:
        for module in ("vault", "embeddings", "journal_writer", "geist_status"):
            stack.enter_context(
                patch.object(import_module("geistfabrik." + module), "datetime", Clock)
            )
        stack.enter_context(patch.object(embeddings, "SentenceTransformer", load_model))
        stack.enter_context(patch.object(real_constructor, "encode", encode))
        stack.enter_context(patch.object(real_constructor, "forward", forward))
        stack.enter_context(
            patch.object(embeddings.EmbeddingComputer, "compute_batch_semantic", compute)
        )
        if case_index == 0:
            with redirect_stdout(io.StringIO()):
                result = InitCommand(create_parser().parse_args(["init", str(vault)])).run()
            if result != 0:
                raise AssertionError("Initialization failed")
            (vault / "_geistfabrik/geists/code/cache_overlap_probe.py").write_text(PROBE)
        args = create_parser().parse_args(
            ["invoke", str(vault), "--date", day, "--explain", *options]
        )
        stream, errors = io.StringIO(), io.StringIO()
        tick = perf_counter()
        with redirect_stdout(stream), redirect_stderr(errors):
            record["exit_code"] = ObservedInvoke(args).run()
        record["invoke_seconds"] = perf_counter() - tick
        record["stdout"] = stream.getvalue().replace(str(vault), "$VAULT")
        record["stderr"] = errors.getvalue()
        if record["exit_code"] != 0 or not record.get("selected"):
            raise AssertionError(record)
    record["database"] = database_state(vault / "_geistfabrik/vault.db")
    record["database_file_sha256"] = hashlib.sha256(
        (vault / "_geistfabrik/vault.db").read_bytes()
    ).hexdigest()
    record["config"] = (vault / "_geistfabrik/config.yaml").read_text()
    record["files"] = {
        str(path.relative_to(vault)): path.read_text() for path in sorted(vault.rglob("*.md"))
    }
    record["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    output.write_text(json.dumps(record, indent=2) + "\n")


def comparator_controls(reference):
    """Corrupt values without changing populations; require the named mismatch."""
    mutations = []
    changed = copy.deepcopy(reference)
    changed["selected"][0]["text"] += " changed"
    mutations.append(("selected", changed))
    changed = copy.deepcopy(reference)
    table = changed["database"]["tables"]["embeddings"]
    blob = table["rows"][0][table["columns"].index("embedding")]
    blob["blob"] = ("0" if blob["blob"][0] != "0" else "1") + blob["blob"][1:]
    mutations.append(("database", changed))
    changed = copy.deepcopy(reference)
    changed["compute_calls"][0]["batch_size"] += 1
    mutations.append(("compute_calls", changed))
    changed = copy.deepcopy(reference)
    changed["tensor_batches"][0]["features"]["input_ids"]["shape"][-1] += 1
    mutations.append(("tensor_batches", changed))
    for field, mutated in mutations:
        try:
            assert_equivalent(reference, mutated)
        except AssertionError as error:
            if str(error) != f"Mismatch in {field}":
                raise
        else:
            raise AssertionError(f"Comparator accepted corrupt {field}")
    return [field for field, _ in mutations]


def stage_sources(work, vaults, notes, edited):
    objects = work / "objects"
    objects.mkdir(exist_ok=True)
    for number in range(notes):
        topic = ("Distributed systems", "Garden soil", "Pottery glazes")[number % 3]
        content = (
            f"---\ncreated: 2023-01-01\nmodified: 2024-01-01\ntags: [authored]\n---\n"
            f"# {topic} {number}\n\n{topic} connects patient observation with experiments. "
            f"What changes when we compare [[note-{(number + 1) % notes:04}]]?\n"
        )
        if number > 2:
            content += (topic + " rewards careful records and practical tests. ") * (number % 9)
        if number == notes - 1:
            content += (topic + " rewards careful records and practical tests. ") * 90
        if edited and number == 1:
            content = content.replace("Garden soil", "Sourdough fermentation")
            content = content.replace("modified: 2024-01-01", "modified: 2024-02-01")
        blob = objects / (hashlib.sha256(content.encode()).hexdigest() + ".md")
        if not blob.exists():
            blob.write_text(content)
            timestamp = 1706788800 if edited and number == 1 else 1706659200
            os.utime(blob, (timestamp, timestamp))
        paths = [vault / f"group-{number % 3}/note-{number:04}.md" for vault in vaults]
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists() or path.read_text() != content:
                path.unlink(missing_ok=True)
                os.link(blob, path)


def share_journals(work, vaults, day):
    paths = [vault / "geist journal" / (day + ".md") for vault in vaults]
    if paths[0].read_bytes() != paths[1].read_bytes():
        raise AssertionError("Journal bytes differ")
    blob = work / "objects" / ("journal-" + day + ".md")
    blob.write_bytes(paths[0].read_bytes())
    for path in paths:
        path.unlink()
        os.link(blob, path)
    # Session journals are generated outputs; give both copies the same input mtime.
    timestamp = datetime.fromisoformat(day + "T12:00:00+00:00").timestamp()
    os.utime(blob, (timestamp, timestamp))


def run(reference, candidate, output, pairs, notes):
    output.mkdir(parents=True, exist_ok=False)
    samples = []
    controls = []
    for pair in range(pairs):
        work = output / f"pair-{pair + 1}"
        work.mkdir()
        vaults = [work / "reference-vault", work / "candidate-vault"]
        stage_sources(work, vaults, notes, False)
        order = [("reference", reference, vaults[0]), ("candidate", candidate, vaults[1])]
        if pair % 2:
            order.reverse()
        for index, (name, day, _) in enumerate(CASES):
            if name == "edit-write":
                stage_sources(work, vaults, notes, True)
            results = {}
            for arm, checkout, vault in order:
                result_file = work / f"{name}-{arm}.json"
                env = {
                    **os.environ,
                    "PYTHONPATH": str(checkout / "src"),
                    "GEISTFABRIK_OFFLINE": "1",
                    "HF_HUB_OFFLINE": "1",
                    "TZ": "UTC",
                    "PYTHONHASHSEED": "0",
                    "OMP_NUM_THREADS": "1",
                    "OPENBLAS_NUM_THREADS": "1",
                    "MKL_NUM_THREADS": "1",
                    "TOKENIZERS_PARALLELISM": "false",
                    "CUDA_VISIBLE_DEVICES": "",
                }
                manifest = {
                    str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in vault.glob("group-*/*.md")
                }
                process = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "--worker",
                        str(checkout),
                        str(vault),
                        str(index),
                        str(result_file),
                    ],
                    env=env,
                    cwd=checkout,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                result_file.with_suffix(".log").write_text(process.stdout + process.stderr)
                if process.returncode != 0 or not result_file.exists():
                    raise RuntimeError(
                        f"{arm} {name}: child exited {process.returncode}; {result_file}"
                    )
                if any(
                    hashlib.sha256(Path(path).read_bytes()).hexdigest() != value
                    for path, value in manifest.items()
                ):
                    raise AssertionError("Invocation modified source notes")
                result = json.loads(result_file.read_text())
                results[arm] = result
                sample = {
                    field: result[field]
                    for field in (
                        "filter_seconds",
                        "invoke_seconds",
                        "peak_rss_kib",
                        "loads",
                        "exit_code",
                    )
                }
                sample.update(
                    pair=pair + 1,
                    arm=arm,
                    case=name,
                    state_sha256=digest(result["database"]),
                    database_file_sha256=result["database_file_sha256"],
                    outputs_sha256=digest(
                        [
                            result[key]
                            for key in ("raw", "filtered", "selected", "filter_report", "stdout")
                        ]
                    ),
                    encode_sha256=digest(result["encode_calls"]),
                    compute_sha256=digest(result["compute_calls"]),
                    tensor_sha256=digest(result["tensor_batches"]),
                )
                samples.append(sample)
                print(
                    f"pair {pair + 1} {name} {arm}: filter {sample['filter_seconds']:.3f}s, "
                    f"{len(sample['loads'])} model loads",
                    flush=True,
                )
            assert_equivalent(results["reference"], results["candidate"])
            before, after = results["reference"], results["candidate"]
            before_loads = sum(row["phase"] == "filter" for row in before["loads"])
            after_loads = sum(row["phase"] == "filter" for row in after["loads"])
            saved_load = int(before["owner_model_loaded"] and before_loads > 0)
            if after_loads != before_loads - saved_load:
                raise AssertionError("Unexpected filtering model load count")
            if len(after["loads"]) != len(before["loads"]) - saved_load:
                raise AssertionError("Unexpected total model load count")
            if pair == 0 and index == 0:
                controls = comparator_controls(before)
            if pair == 0:
                archive = output / (name + ".json.gz")
                canonical = {
                    key: value
                    for key, value in results["reference"].items()
                    if key not in {"loads", "filter_seconds", "invoke_seconds", "peak_rss_kib"}
                }
                archive.write_bytes(gzip.compress(json.dumps(canonical).encode(), mtime=0))
            if name in {"cold-write", "edit-write"}:
                share_journals(work, vaults, day)
    summary = {}
    for name, _, _ in CASES:
        summary[name] = {
            arm: {
                field: median(
                    row[field] for row in samples if row["case"] == name and row["arm"] == arm
                )
                for field in ("filter_seconds", "invoke_seconds", "peak_rss_kib")
            }
            for arm in ("reference", "candidate")
        }
    result = {
        "reference": str(reference),
        "candidate": str(candidate),
        "pairs": pairs,
        "notes": notes,
        "summary": summary,
        "samples": samples,
        "comparator_controls": controls,
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    result["environment"] = {
        "completed_at_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "cpu_info": next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "cpu_quota": Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
        "installed_packages": {dist.metadata["Name"]: dist.version for dist in distributions()},
        "clock": "case day at noon UTC; all four persistent wall-clock consumers patched",
        "filesystem": "immutable shared source and journal hard links; no stat fields omitted",
        "threads": 1,
        "device": "CPU",
        "os_page_cache": "not cleared",
    }
    result["sources"] = {}
    for arm, checkout in (("reference", reference), ("candidate", candidate)):
        result["sources"][arm] = {
            "revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=checkout, text=True
            ).strip(),
            "files": {
                str(path.relative_to(checkout)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((checkout / "src/geistfabrik").rglob("*.py"))
            },
            "lock_sha256": hashlib.sha256((checkout / "uv.lock").read_bytes()).hexdigest(),
            "model_files": {
                str(path.relative_to(checkout)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((checkout / "models/all-MiniLM-L6-v2").rglob("*"))
                if path.is_file()
            },
        }
    result["archives"] = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(output.glob("*.json.gz"))
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), Path(sys.argv[5]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("reference", type=Path)
        parser.add_argument("candidate", type=Path)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--pairs", type=int, default=3)
        parser.add_argument("--notes", type=int, default=32)
        args = parser.parse_args()
        if sys.platform != "linux":
            parser.error("this runner's resource accounting requires Linux")
        if args.pairs < 1 or args.notes < 3:
            parser.error("pairs must be positive and notes must be at least three")
        run(
            args.reference.resolve(),
            args.candidate.resolve(),
            args.output.resolve(),
            args.pairs,
            args.notes,
        )
