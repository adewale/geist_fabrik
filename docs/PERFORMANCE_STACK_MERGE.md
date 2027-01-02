# Performance stack integration

PR #105 was merged into PR #104's branch. The topic branch had meanwhile advanced
to `abc14c899493b3c5b006707a959e5ce68bb2d44e`, including newer `main` changes.
Merge commit `56b1e07` integrates that topic revision with the performance stack.

The single conflict was in `InvokeCommand._filter_suggestions`. The resolution
keeps the independent filtering cache and shared session model, and passes
`vault_path=self._vault.vault_path` to the filter so filesystem-aware source
exclusions remain effective. The upstream eight-item CPU batch cap is retained.

The original startup and model-sharing measurements remain bound to their
original runtime hashes. They are not measurements of this combined revision.

## Refreshed real-model comparison

A single integration pair replayed all six scenarios against the latest topic
revision: 12 fresh-process invocations on 32 varied-length synthetic notes.
This is a correctness check collected alongside validation, without a new timing
claim. The production encoder, filtering, selection and storage implementations
were used, with all expected generators required to complete successfully.

All corresponding comparisons matched:

- Ordered raw, filtered and selected outputs, stage counts and generator outcomes.
- Cache activity, actual encode requests, token tensor shapes/masks and vector bytes.
- All 25 persistent tables, every row, column and BLOB, and the physical SQLite file digest.
- Saved journals and configuration.

The current writer persists a random journal-recovery generation. The integration
fixture supplies the same explicit generation input to both arms, alongside the
same observation clock and shared immutable source identities. The new generation
table is compared in full; it is not removed from the comparison. Production
generation randomness is unchanged.

[Receipts and source/model hashes](../benchmarks/results/stack-merge/summary.json)
bind the resolved source files to the tested tree. The candidate revision field
records the pre-commit parent because the merge was being committed; its per-file
runtime hashes were independently checked against merge commit `56b1e07`.
Compressed complete captures for each scenario are in the same directory.

The fixture is the existing `scripts/benchmark_filter_model.py` with
[this journal-generation input patch](../benchmarks/results/stack-merge/journal-generation-fixture.patch)
applied to a standalone copy. The full runner and per-process captures are also
retained at `/workspace/merge-proof/`. All four corruption controls were rejected.

## Validation

The focused merge checks passed: 79 tests covering model sharing, lazy imports,
CPU performance rewrites, source eligibility, journal paths, CLI/filtering, topic
commands and embedding integration.

`./scripts/validate.sh` completed with exit 0 on the combined source:

- 2,513 unit tests passed, one skipped, eight deselected; 24 subtests passed.
  All 45 bundled geists produced output in the firing gate.
- 100 integration tests passed, nine deselected.
- Branch coverage: 4,006/4,754 = 84.27%, above the unchanged 70% floor.
- All 158 automatic acceptance criteria passed, with no parse/evidence problems.
- Ruff, mypy strict, ty, table-use, security and pinned workflow lint passed.
- Both artifact passes and isolated installed-wheel smoke passed, including real
  offline inference and both CLI entry points. The dependency lock was unchanged.

## Forwarding to main

PR #96 was merged independently into `main` at
`7e638b80931f16d08eb4b5c68f0d117fb8887771` while the performance integration was
being validated. Its tree matches the topic baseline `abc14c8`. After merging
#104 into the topic branch, a follow-up PR forwards the performance stack to
`main`. This does not change the runtime, dependencies or model files relative
to the validated integration commit `56b1e07`; only merge ancestry and this
provenance note change.
