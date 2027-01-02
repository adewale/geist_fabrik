# Configuration (`_geistfabrik/config.yaml`)

Every key GeistFabrik actually reads, with its default. `geistfabrik init`
writes a starter file. Unknown keys and malformed values are rejected before
GeistFabrik creates its database, journal, or imports vault plugins. Execution
`timeout` is limited to 1–3600 seconds and persisted consecutive `max_failures`
to 1–100.

The full historical spec schema (some of it aspirational) lives in
`specs/geistfabrik_spec.md`; **what is actually wired is recorded in
`specs/SPEC_STATUS.md`** and enforced by `tests/unit/test_spec_config_sync.py`.

## Example

```yaml
# Which geists run (omitted = enabled). Disable with false.
default_geists:
  pattern_finder: true
  cluster_mirror: false

# Allowlist of metadata-inference / vault-function modules under _geistfabrik/
# (empty = load all). A module not listed here is not loaded.
enabled_modules: []

# Geist execution
geist_execution:
  timeout: 30          # seconds per geist (overridden by --timeout)
  max_failures: 3      # disable after N consecutive failures (persisted)

# Suggestion filtering pipeline
filtering:
  boundary:
    enabled: true
    exclude_paths: ["Private/", "People/"]  # folders whose notes never surface
  novelty:
    window_days: 60     # look-back for "have I seen this before?"
    threshold: 0.85     # cosine similarity above which a suggestion is stale
  diversity:
    threshold: 0.85     # near-duplicate cutoff within one session
  quality:
    min_length: 10
    max_length: 2000

# Session output
session:
  default_suggestions: 5   # default-mode count (overridden by --count)

# Storage: keep temporal embeddings for the N most recent sessions (0 = all).
session_embedding_retention: 730

# Clustering / cluster labelling
clustering:
  labeling_method: keybert   # or "tfidf"
  min_cluster_size: 5
  n_label_terms: 4

# Vector search backend
vector_search:
  backend: in-memory         # or "sqlite-vec" (needs the [vector-search] extra)
  # Deprecated/reserved compatibility shapes; accepted and round-tripped but
  # not currently applied by the backends.
  backends:
    in_memory:
      lazy_load: false
    sqlite_vec:
      index_type: flat
      cache_size_mb: 100

# Date-collection (journal) note splitting
date_collection:
  enabled: true
  min_sections: 2
  date_threshold: 0.5
  exclude_files: []          # glob patterns, e.g. "Templates/*.md"
```

## Resolution order

- **Timeout / count**: explicit CLI flag (`--timeout`, `--count`) wins; otherwise
  the config value; otherwise the built-in default (30s, 5).
- **`exclude_paths`**: when the boundary filter is enabled, it drops a suggestion
  whose structured `Suggestion.notes` references a note under one of these
  prefixes. It does not prevent trusted Python plugins from reading those notes,
  inspect arbitrary suggestion prose, or apply under `--no-filter`/the diagnostic
  `test` command. Treat it as an output-reference filter, not an access-control or
  redaction boundary.

Directory exclusions follow the vault filesystem. If `Templates/` and
`templates/` name the same directory, both spellings are excluded. The same rule
applies to `geist journal/` and literal folders in configured exclusions. Distinct
folders on a case-sensitive volume stay distinct. A symlink to another folder
does not make that folder an alias.

## Notes on divergence from the spec

A few spec keys are deliberately not config-driven (see `SPEC_STATUS.md`):
embeddings model/dimensions/weights are fixed constants; `tracery.max_depth` is
hardcoded; logging is console-based (no `logging.log_file`); filtering
strategy *order* and per-filter `enabled`/`method` toggles are not exposed.
The legacy `vector_search.backends.in_memory.lazy_load` and
`sqlite_vec.index_type`/`cache_size_mb` fields are accepted with strict types
and bounds for existing vaults, but are reserved/deprecated and currently have
no operational effect.
