# Sharing the filtering model

Filtering now borrows the session's already-loaded model instead of loading a
second copy. `EmbeddingComputer.share_model()` returns a lazy borrower with a
fresh, independently owned text cache. It acquires the model and device only
when inference is needed. Each filtering pass closes its borrower without
clearing the session's cache or releasing the session's model.

Sharing cached text vectors would change which texts reach an encode call. That
can change padding, batch shape and floating-point results. This change shares
the model object and retains filtering's original fresh-cache behavior, cache
budget, deduplication, eviction policy, encode arguments and ordering. It adds no
cross-command or global model cache.

The source is PR #104 at `2de0ac95610417ad3229551c12e6302662d90ffd`.
The candidate runtime is `55ae41a`. Only `embeddings.py` and `commands/invoke.py`
change runtime behavior. Filtering rules, numerical operations, selection seeds,
model files and dependency lock are unchanged.

The measurements below are pinned to that original runtime. Later topic-branch
changes and their separate integration verification are recorded in
[the stack merge report](PERFORMANCE_STACK_MERGE.md). Reproduce the original
measurements from commit `ea538d8`, whose runtime matches `55ae41a`.

## Verification method

The runner executes the production `InvokeCommand.run()` path with the real
bundled MiniLM model on CPU. All 45 bundled geists plus one controlled probe run
in the ordinary cases. The probe emits source-note text verbatim, including a
duplicate, to exercise an actual overlap between the session cache and filtering.
One case runs just that probe after the source embeddings are cached.

The final workload contains 32 synthetic notes across three directories and
three subjects, with varied lengths and a long note that exercises token
truncation. Each command launches a new process. Six cases cover:

1. A cold invocation that writes a session journal.
2. A reopened preview on the same date.
3. Filtering after all source vectors are cached, with no earlier model load.
4. A source edit and journal write on the next date.
5. A later preview with saved suggestion history.
6. The same pipeline with filtering disabled.

Reference and candidate receive the same fixed observation clock. Source files
are immutable shared hard links, staged for both arms before either invocation.
After journal bytes match, journals become shared inputs for later invocations.
This gives the copies identical inode, ctime and mtime identities as well as
content. Every invocation checks that source notes remain unchanged.

The comparison requires equality of:

- All ordered raw, filtered and selected suggestions, filter-stage counts and
  generator outcomes, with every expected generator completing successfully.
- CLI stdout, after replacing only the differing absolute vault prefix.
- Every embedding request, cache hit/miss counters and retained cache size.
- Every real encoder call's input texts, arguments and exact output-array bytes.
- Actual token-tensor shapes, dtypes and byte digests, including padding masks.
- Every persistent SQLite table, column, row and BLOB, schema and version.
  No timestamp, source fingerprint, history row or noise assignment is omitted.
- The physical SQLite file digest, saved journal bytes and configuration.

Observation hooks call the original implementations. The four persistent
wall-clock consumers receive the same explicit time; no inference, filtering,
ranking or storage algorithm is substituted. Tests separately cover empty and
cheaply rejected inputs, disabled filtering, loader failure/retry, cleanup after
an encoder error, and model lifetime when an owner closes before its borrower.

Four corruption controls change a selected text, a stored embedding byte, a
requested batch size or an actual tensor width, preserving row populations.
The comparator must reject each at the named field. Child failure, a missing
report, a missing generator or an empty selected output fails the run.

## Results

The final [receipts](../benchmarks/results/filter-model/summary.json) contain all
36 successful invocations: three alternating pairs across six scenarios. All 18
corresponding comparisons passed. Reference and candidate matched on all 24
persistent tables, the complete SQLite file digest, every ordered output and
every cache/encode/token-tensor trace. The four corruption controls were rejected.

Model construction fell from **30 to 18 loads** across the run. When the session
already had a model, filtering loaded no additional model. When filtering was the
first stage to need one, both versions loaded exactly one.

| Scenario | Loads per command, reference → candidate | Filter seconds, reference median (range) | Filter seconds, candidate median (range) | Peak RSS MiB, reference → candidate |
| --- | ---: | ---: | ---: | ---: |
| [Cold write](../benchmarks/results/filter-model/cold-write.json.gz) | 2 → 1 | 2.372 (2.347–2.587) | 2.385 (2.185–2.515) | 1044.4 → 1000.2 |
| [Reopened preview](../benchmarks/results/filter-model/warm-preview.json.gz) | 2 → 1 | 2.328 (2.135–2.670) | 2.656 (2.303–2.835) | 1037.9 → 993.7 |
| [Cached sources / probe only](../benchmarks/results/filter-model/cached-source.json.gz) | 1 → 1 | 0.236 (0.235–0.402) | 0.210 (0.190–0.269) | 828.6 → 828.6 |
| [Edit and next-day write](../benchmarks/results/filter-model/edit-write.json.gz) | 2 → 1 | 2.806 (2.626–3.092) | 2.796 (2.671–2.932) | 1051.9 → 1008.9 |
| [Later history preview](../benchmarks/results/filter-model/history-preview.json.gz) | 2 → 1 | 3.258 (2.947–3.564) | 3.010 (2.984–3.508) | 1023.3 → 993.7 |
| [Filtering disabled](../benchmarks/results/filter-model/unfiltered.json.gz) | 1 → 1 | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 838.8 → 838.9 |

**Latency improvement is inconclusive on this workload.** Paired filter-time
differences change sign, ranges overlap, and the reopened-preview median is
slower for the candidate. No reliable end-to-end speedup is claimed. The measured
benefits are eliminated model loads and roughly 30–44 MiB lower median peak RSS
in the four scenarios that otherwise loaded a second model. Cached-source and
unfiltered cases show no meaningful RSS reduction. Slower observations remain
in the receipts.

The receipts also include complete invocation timings. `invoke_seconds` starts
after imports and fixture initialization; it is not an interpreter-startup CLI
measurement. Peak RSS is sampled after invocation/state capture, before report
serialization. Observation hooks use
unbound class methods so they do not retain models through bound-method cycles.

Measurements used Python 3.12.14, the locked PyTorch 2.9.0 and SentenceTransformers
5.1.2, an AMD EPYC 7763 and a four-CPU cgroup quota. Inference/native pools were
limited to one thread. Model, dependency-lock, runtime and runner digests match
the measured files. Token traces include batches padded to 256 tokens and
several shorter widths.

The linked compressed JSON files retain the first pair's complete equivalent
captures, including every stored vector and row. The remaining pairs retain
per-arm state/output/tensor digests and checked CLI exit codes. Full captures and
logs for all pairs are also retained in the Cloud workspace at
`/workspace/filter-model-verification/`. Earlier 12-note and 3-note diagnostic
runs overlapped validation and are excluded from these measurements.

## Reproduction

On Linux, use candidate checkout `ea538d8` for the original measurements. Install
the locked dependencies and materialize Git LFS model files in both checkouts.
Run after other validation and CPU-intensive jobs finish:

```sh
git worktree add --detach ../filter-reference 2de0ac95610417ad3229551c12e6302662d90ffd
git -C ../filter-reference lfs checkout
uv sync --locked --extra vector-search
uv run --frozen python scripts/benchmark_filter_model.py ../filter-reference . \
  --pairs 3 --notes 32 --output ../filter-model-verification
```

The output directory must be new. It retains full per-process captures and logs,
compact timing/load receipts and compressed complete captures for the first pair.
The summary binds installed dependencies, model files, source code and runner to
their digests. No OS page cache clearing is attempted. Three pairs and alternating
arm order are fixed before timing; slower samples remain in the record.

## Validation

`./scripts/validate.sh` completed with exit 0:

- 2,489 unit tests passed, one skipped, eight deselected; 24 subtests passed.
  The firing gate observed output from all 45 bundled geists.
- 88 integration tests passed, eight deselected.
- Branch coverage: 3,958/4,706 = 84.11%, above the unchanged 70% floor.
- All 158 automatic acceptance criteria passed, with no parse/evidence problems.
- Ruff, mypy strict, ty, table-use, security and pinned actionlint checks passed.
- Both wheel/sdist artifact passes and isolated installed-wheel smoke passed,
  including real offline inference and both CLI entry points. The dependency
  lock remained unchanged.

The nine new model-sharing regressions also passed separately after adding the
explicit check that the owner's batch-sensitive cached vector survives two
filtering passes. The validation invocation used the checksum-verified Go 1.27.5
SDK for actionlint, avoiding the previous environment's GNU Go name collision.
No repository validation commands were bypassed or changed.

## Scope

These checks cover one controlled CPU workload, including complete stored state
and multiple command sequences. They do not establish large-vault scaling or
native GPU behavior. Timings include observational hooks and should be read with
their ranges. Model sharing is useful when the session has already loaded the
model; a cached-source invocation that first needs the model during filtering
still loads it exactly once. Filtering's numerical work is preserved.
