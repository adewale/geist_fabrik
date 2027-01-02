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

## Reproduction

On Linux, install the locked dependencies and materialize Git LFS model files in
both checkouts. Run after other validation and CPU-intensive jobs finish:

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

## Scope

These checks cover one controlled CPU workload, including complete stored state
and multiple command sequences. They do not establish large-vault scaling or
native GPU behavior. Timings include observational hooks and should be read with
their ranges. Model sharing is useful when the session has already loaded the
model; a cached-source invocation that first needs the model during filtering
still loads it exactly once. Filtering's numerical work is preserved.
