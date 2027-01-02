# CLI startup and topic inspection

The first performance improvement from the RoteFabrik comparison removes neural
library imports from commands that do not use them. Topic inspection already
avoided constructing an embedding session, but importing the package, command
registry and command base still imported PyTorch and Transformers.

Public package exports and command classes now resolve on first access. Argument
parsing finishes before command resolution. `BaseCommand` imports `Session` and
`VaultContext` when creating an execution context. Public object identities,
`__all__`, discovery through `dir()`, and static type checking remain supported.
Import errors still propagate when a caller requests the affected functionality.

These measurements remain pinned to the original runtime. See the
[stack merge report](PERFORMANCE_STACK_MERGE.md) for validation after integrating
the later topic-branch changes.

## Lessons applied

The sources are RoteFabrik's
[porting lessons](https://github.com/adewale/RoteFabrik/blob/c7f717fe4da711a2aa08ca2966c18baceadee730/Porting_lessons.md#7-benchmark-equivalent-work)
and its historical
[performance audit](https://github.com/adewale/RoteFabrik/blob/c7f717fe4da711a2aa08ca2966c18baceadee730/benchmarks/scale/audit.md#performance-investigations-to-prioritize).

- Include process startup in CLI measurements, and separate first indexing,
  a new process reusing the index, and an edit followed by another process.
- Compare output and stored decisions. A matching default view or row count can
  conceal different memberships or missing writes.
- Preserve session history. Skipping semantic snapshots for graph-only invokes
  would change later temporal suggestions; this change keeps session creation's
  existing embedding and history work.
- Preserve inference batch shape, numerical reductions, ordering and cache
  identities. RoteFabrik found downstream clustering differences despite vectors
  passing tolerance checks. This change touches none of those algorithms.

The current Python implementation already reuses exact-text embeddings through a
bounded cache and passes the session's embedding computer to cluster labelling.
Those mechanisms were retained. Filtering still constructs its own computer; a
separate investigation could measure sharing its model while retaining per-phase
cache behavior and inference batch shape.

## Measurement method

Reference: PR #96 at `529c1271ee3d5209113f53fc69e4d62b844f3cde`.
Candidate runtime: `a4c5933` (the later commit adds documentation and evidence).
The extraction/selection modules, inference, storage, dependency lock and bundled
model bytes are unchanged. Only four runtime files differ: the package exports,
CLI dispatcher, command exports and command base.

The runner uses one locked Python environment for both checkouts and verifies the
package path actually imported by each worker. Three pairs were chosen before
timing, alternating reference/candidate order. Each arm has 32 synthetic short
Markdown notes in three sibling directories, with explicit creation/modification
dates, fixed mtimes and authored tags. An edit changes one note's subject and mtime.
Every command launches a fresh process. OS page caches are not cleared.

The runner checks exact stdout and all rows of the topic catalog, memberships,
scores, evidence spans, extraction state, source errors and physical provenance.
It also compares logical notes, links and authored tags, checks source bytes stay
unchanged, and compares counts in every database table. Filesystem stat fingerprints
are excluded from logical note comparison because inode and ctime differ between
copies. Lexical history's wall-clock observations are compared by counts only;
this is not a full-history equivalence study.

Raw samples record wall time, CPU time, peak RSS, child exit status, loaded neural
modules and evidence digests. The report also records installed package versions,
the dependency lock digest, per-file runtime digests and the four-CPU cgroup quota.
The comparison uses the locked PyTorch 2.9.0 distribution, rather than the different
installed reference versions used in RoteFabrik's historical study.

## Results

[Raw paired samples](../benchmarks/results/startup/paired.json) include all 24 successful
commands. Medians below use three pairs on the same otherwise-idle Cloud machine
(AMD EPYC 7763, four-CPU quota, Python 3.12.14).

| Phase | Reference seconds (range) | Candidate seconds (range) | Speedup | Reference / candidate peak RSS, MiB |
| --- | ---: | ---: | ---: | ---: |
| CLI help | 7.236 (5.922–8.261) | 0.062 (0.055–0.078) | 117.17× | 802.7 / 18.5 |
| First topic inspection / new index | 6.911 (6.593–8.361) | 2.061 (1.743–2.388) | 3.35× | 820.0 / 158.7 |
| Repeat topic inspection / new process | 6.392 (6.324–7.200) | 1.675 (1.671–1.783) | 3.82× | 805.5 / 144.2 |
| Topic inspection after one edit | 6.955 (6.535–7.195) | 1.861 (1.554–2.067) | 3.74× | 820.3 / 159.7 |

Reference processes imported `torch`, `sentence_transformers` and `transformers`
in every phase. Candidate processes imported none of them. Every paired evidence
digest matched. Repeat inspection used 82.1% less peak RSS. The runner and runtime
digests, medians and successful child statuses were checked independently after
collection.

An [earlier diagnostic run](../benchmarks/results/startup/diagnostic-overlapped.json)
overlapped validation jobs and used the runner before its provenance receipts were
added. Its observations are retained but excluded from the table above.

## Reproduction

On Linux, use candidate checkout `2de0ac9` with the locked dependencies installed
to reproduce the original timing table:

```sh
git worktree add --detach ../geist-reference 529c1271ee3d5209113f53fc69e4d62b844f3cde
uv sync --locked --extra vector-search
uv run --frozen python scripts/benchmark_startup.py ../geist-reference . \
  --pairs 3 --notes 32 --output startup-results.json
```

Run timings after validation and other CPU-intensive jobs finish. The test suite's
shared imports and constructor stubs are not used by the benchmark. Fresh-process
regressions separately block neural imports during help and real topic inspection,
exercise repeat/edit behavior, resolve every public export to its original object,
and check that requesting `Session` still reaches its dependency.

## Validation

- Canonical unit lane: 2,479 passed, one skipped, eight deselected; 24 subtests
  passed. All 45 bundled geists produced a suggestion in the suite.
- Canonical integration lane: 88 passed, eight deselected. Branch coverage:
  3,951/4,704 = 83.99%, above the unchanged 70% floor.
- All 158 automatic acceptance criteria passed; no evidence or parse problems.
- Ruff, mypy strict, ty, database-table and security checks passed. The nine
  import-boundary regressions also passed as a separate focused run.
- Topic quality evaluation passed without policy, annotation or threshold changes.
- Both wheel/sdist artifact passes and isolated installed-wheel smoke passed,
  including real offline inference and both CLI entry points. The dependency
  lock remained unchanged.
- The validation wrapper exited 1 solely because its `go run` workflow-lint command
  found the GNU Go board game at `/usr/bin/go`. The official actionlint 1.7.12
  Linux release was verified against its published SHA-256 checksums and run
  directly with exit 0. Workflow files were unchanged. The binary archive digest
  was `8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8`.

## Scope

These are startup and short-note topic-inspection measurements on one Linux host.
They establish neither a complete-invocation speedup nor scaling on a large vault,
native macOS performance or broad topic quality. PR #96's independent quality,
unused-form and human-review gates remain unchanged. A follow-up could profile
warm-index NLP imports, while preserving extractor identity checks and failures.
