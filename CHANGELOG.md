# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- Session journals are recognized by directory identity, including differently
  capitalized folder names on macOS. Suggestions, temporal queries, lexical
  analysis and topic indexing exclude these sessions while preserving distinct
  user folders on case-sensitive filesystems. Lexical policy 8 rebuilds existing
  baselines so previously indexed session text is no longer analyzed (#102).

### Added
- Automatic local YAKE topic extraction, derived tags and source evidence in SQLite.
  Inspect with `geistfabrik topics`; query through VaultContext and Tracery.
- Schema v16 migrates automatically and additively. Source notes and authored tags
  remain unchanged; extraction/source errors explicitly block complete corpus queries.


### Changed
- Filtering borrows the session's model lazily while retaining a fresh text
  cache, original inference batches and independent cleanup for each pass.
- CLI help and topic inspection defer neural imports; public API objects load on
  first access while session creation keeps its existing embedding/history work.
- Topic indexing now shares source eligibility, persists physical provenance,
  preserves discovery failures, and rejects hidden Markdown/HTML metadata.
  Validation enforces the committed dependency lock and frozen quality gates.
- Link-density analysis counts body words without computing unrelated voice
  metadata, retaining user inference overrides, and reads graph degrees directly
  from flat adjacency offsets. Note body projection imports its parser only on
  uncommon fallback paths; empty graph queries avoid temporary array slices.
- Note ingestion and analysis share validated frontmatter/body representations;
  bounded YAML loading enforces quotas in a single composition pass. Lexical
  capture reuses its grammar and streams visible text into tokenization.
- Link traversal uses a canonical graph with dense note IDs and flat adjacency
  arrays. Unlinked-pair and phrase-isolation checks avoid repeated path resolution
  and string-pair hashing while retaining source boundaries and traversal order.
  Backlink/outgoing APIs return independent lists, so caller mutations cannot
  corrupt subsequent graph queries.
- CPU embedding batches are bounded to reduce the model's working set; GPU
  batching and the full-precision model remain unchanged.
- Schema v15 retains captured evidence across operational pauses and extraction
  changes, establishes confirmed baselines on resume, and captures newly seen
  notes after bootstrap. Disabled word-burst geists skip lexical indexing.
- Word-burst populations exclude private sources before statistical analysis.
  Questions refill rejected or already-saved candidates, prefer content phrases
  over leading-article variants, and report gaps in decline reference periods.
- Optional large phrase analyses save exact decoding progress across invocations,
  report deferred work, and avoid disabling the geist for budget exhaustion.
  Source collection and indivisible operations can still require a larger budget.
- Lexical extraction policy 7 excludes hidden HTML syntax and non-prose elements
  from both counts and current excerpts. Escaped Markdown labels remain literal
  text, and code/quote filtering preserves HTML closing syntax without admitting
  excluded prose. Upgrading an earlier PR build rebuilds lexical baselines and
  archives incompatible captured observations; notes, embeddings and saved
  questions remain intact. Trigrams remain opt-in with `ngram_max: 3`.
- Canonical vector normalization and scores now share an explicit adjacent-pair
  float64 tree. Scalar, batch and refinement decisions agree above NumPy's
  previous reduction-buffer boundary. Some final score bits change from earlier
  PR builds; stored embeddings and the certified BLAS decision interface remain.
- Word-burst analysis reuses unchanged selected observations across days within
  the same weekly frame, refreshing displayed dates and provisional flags.
  Schema v14 adds compact stable-ID presence vectors without resetting captured
  history. Source collection, prepared series and exact-series reuse have explicit
  memory bounds; frequencies and ordered findings retain their exact semantics.
  See [phrase research and evaluation](docs/word_burst_phrases.md).
- All geist idea queries and final citation checks now exclude root `Templates/`
  sources and honor enabled privacy boundaries, including virtual entries and
  ambiguous aliases. Recent-focus questions use entry dates for virtual notes;
  seasonal tag questions require evidence across distinct season-years.
- Word-burst questions reject function-word-only lenses without changing exact
  extraction or model findings. Saved factual identities survive the short
  novelty window; changed hedging evidence and disjoint later episodes remain
  eligible. Generic prompts retain the configured novelty window.
- Automatic additive schema v13 preserves cached word-burst abstention reasons
  and population counts for `invoke --explain`, and indexes durable evidence
  lookups. Only the derived result cache is invalidated; lexical observations,
  notes, embeddings and saved questions are preserved.
- Shared prepared-vector primitives now support certified BLAS threshold and
  mean decisions, exact batched top-k, corresponding pairs and streamed pair
  matches. Session inference, filtering and labels share a bounded exact-text
  cache; in-memory snapshots invalidate on same-length replacements. Surprisal
  and churn now use canonical scores and stable ties, so ambiguous neighbour
  membership and derived values can change. See
  [semantic primitive contracts](docs/SIMILARITY_PRIMITIVES.md) and
  [matched measurements](docs/SIMILARITY_PRIMITIVES_BENCHMARK.md).

### Breaking Changes
- **Word and phrase changes in one geist:** `word_burst` now samples rising and
  declining episodes, with two-word phrases enabled by default and optional
  three-word phrases. Existing
  explicit `ngram_max: 1` settings remain words-only. Extraction version 5 adds
  parser-owned link/image and quote boundaries, shared Unicode word spans, and
  host-independent declared calendar days; the next
  sync rebuilds incompatible lexical baselines and archives captured observations.
  Observed phrase history starts at that baseline; old prose is not reconstructed.
  Core notes, embeddings and saved session questions remain intact. Automatic
  additive schema v12 adds optional episode identities to saved suggestions and
  avoids frequency rewrites for chronology-only edits. Overlapping episodes are
  suppressed across wording/window changes by the normal novelty-history policy.
  Large-count likelihood decisions and pruning now use conservative error bounds
  with adaptive exact-log comparisons for ambiguous cases, including exact ties.
  Prevalence and cached findings retain integer counts, compare exact ratios,
  and display distinct percentages at sufficient precision.
- **Shared semantic arithmetic:** scalar, batch, in-memory neighbour search,
  temporal comparisons and suggestion filters share scale-safe float64 cosine
  arithmetic with exact nonzero direction identity. In-memory searches cache
  immutable normalized directions; optional sqlite-vec search scores remain
  native float32. Duplicate text is suppressed even for zero embeddings. Centroid
  dispersion uses shifted float64 offsets so repeated identical vectors cannot
  invent vocabulary expansion. Stored embeddings remain float32.
- **Lexical schema v11:** automatic additive migration preserves existing notes
  and embeddings. No rebuild is required. The new word-burst geist indexes prose
  incrementally and supports reconstructed dated cohorts and prospective observed
  additions. Extraction-policy changes retain inactive histories separately. PR extraction
  version 2 repairs source/native-path exclusions and rebuilds earlier PR lexical
  baselines. Full-evidence boundary checks precede bounded suggestion references;
  skipped reads retain conservative observation bounds, and near-one likelihood
  ratios avoid cancellation.
- **Duplicate geists merged.** Geists whose job duplicated another's were
  merged into the one truest to the vision (claims that are true of the named
  notes, grounded in the user's notes, sampling rather than ranking). The full
  map is in `specs/SPEC_STATUS.md` ("Geist merges"). Removed ids are ignored
  if they remain in a `default_geists:` config. Surviving geists gained:
  - surprisal (from unexpected_neighbour): varied closing questions.
  - creative_collision (from note_combinations, temporal_mirror): neutral
    pairing templates; pairs created 2+ years apart get a cross-era framing
    with real creation dates instead of "period 7".
  - what_if (from perspective_shifter, transformation_suggester,
    random_prompts, temporal_contrast's prompt): lenses, constraints,
    "an origin, not an artifact", "split into N questions", rewriting a recent
    note or one left alone longest; every prompt names a note. random_prompts
    never named one, so filtering dropped all of its output.
  - concept_cluster (from semantic_neighbours, pattern_finder's cluster
    branch): says when none of a cluster's notes link to one another.
  - question_harvester (from questioning_mind): prefers question-dense notes
    and reads a note full of questions back as one suggestion.
  - this_time_last_year (from on_this_day, seasonal_revisit): same day, then
    +/-7 days, then the same season, in any earlier year.
  - temporal_clustering (from seasonal_topic_analysis): one season's thread;
    a cross-season link only when measured; ignores notes dated after the
    session.
  - concept_drift (from session_drift, drift_velocity_anomaly): "You've
    rewritten [[X]] since your session on ...", and whether it has been
    changing more lately.
  - creation_burst (from burst_evolution): names burst-day notes rewritten
    since. attention_shift (from cluster_evolution_tracker): samples among
    shifted notes; the cluster-label API is kept.
  - recent_focus (from anachronism_detector): says an old note resembles
    recent work "more than anything else you've worked on lately" only when
    measured, with the real year gap.
  - stub_expander and orphan_connector (from complexity_mismatch):
    orphan_connector is now a code geist that names an orphan's nearest notes
    and asks long orphans "split it, or link it?". link_density_analyser
    (from metadata_outlier_detector and metadata_driven_discovery's pattern 1)
    states the vault median and groups isolated notes. task_archaeology (from
    metadata_driven_discovery's pattern 3) asks "revive or archive?".
    bridge_builder (from island_hopper) names the hub's cluster.
  - hub_explorer uses `$vault.hubs(5, 3, 100)`: `hubs()` gains `min_words`,
    so a stub that stub_expander asks to expand is never called a hub to split.
- **Retired the opposition geists** columbo, dialectic_triad,
  antithesis_generator and blind_spot_detector. Each needed to know when one
  note opposes or contradicts another, and sentence embeddings measure topic,
  not stance (contradictions score *higher* than paraphrases on the bundled
  model), so "least similar note" stood in for "opposite". A working version
  needs an opt-in NLI model and a cached tension index
  (`specs/research/OPPOSITION_GEISTS_RESEARCH.md`). contradictor (a question
  about one sampled note) and assumption_challenger (quotes unhedged
  certainty) stay. `contrarian_to` is re-documented as "least similar in
  topic". Leftover ids in `default_geists:` config are ignored.
- **Retired** temporal_voice and temporal_contrast: the past/future tense
  signal (an "-ed" heuristic) labelled status tables as "past" and no real
  note as "future". voice_absence no longer claims notes "look backward".
  The `past_focused_notes` / `future_focused_notes` vault functions, which
  selected notes by the same heuristic, are removed.
- **Moved to `examples/geists/`** as extension examples (not bundled):
  note_combinations, semantic_neighbours and transformation_suggester
  (Tracery), metadata_outlier_detector (code).
- Retired the `hermeneutic_instability` geist. Semantic vectors are cached by
  note content, so an unchanged note's representation never varies between
  sessions; the geist could only report an old edit as unexplained
  "interpretive drift". `concept_drift` covers notes rewritten since an
  earlier session. A leftover `hermeneutic_instability:` entry in
  `default_geists` config is ignored.
- `VaultContext` now excludes geist journal session notes (`geist journal/`)
  from every vault-wide lookup: `notes()`, `neighbours()`, `backlinks()`,
  `outgoing_links()`, `graph_neighbours()`, `hubs()`, `orphans()`,
  `recent_notes()`, `old_notes()`, `random_notes()`, `unlinked_pairs()`,
  `get_clusters()`, `get_all_embeddings()`, `surprisal_scores()` and
  `neighbour_churn()`, and so from every vault function built on them. Journal
  notes are dropped before any top-N cut, never count as a link endpoint, and
  no longer make a user's link ambiguous (a session note named `2025-01-15`
  used to leave the user's `[[2025-01-15]]` unresolved). **Custom geists**
  that relied on seeing session notes in these lookups should call the new
  `VaultContext.journal_notes()`; `get_note()`, `get_embedding()` and
  `resolve_link_target()` still return a journal note when asked for it
  explicitly. `notes_excluding_journal()` is now an alias of `notes()`. The
  per-geist journal filters in the bundled geists were removed.

### Added
- Tracery save actions: `[key:rule]` expands a rule once and saves it,
  `[key:POP]` discards it, and `#[key:rule]symbol#` saves it only while that
  tag expands. Only `[identifier:` starts an action, so `[[wikilinks]]` stay
  literal. Grammar preflight (loading and `geistfabrik validate`) rejects
  malformed actions.
- `$vault.note_pairs(count)` vault function: pairs of two different notes as
  `"[[A]]|||[[B]]"`, for use with save actions and `.split_seed` /
  `.split_neighbours`.
- `VaultContext.journal_notes()`: the explicit accessor for session notes.
- Built-in metadata keys `root_ttr` (unique words / sqrt(total words), a
  length-corrected lexical diversity that cannot exceed sqrt(word_count), so
  stubs no longer look rich; on real prose it still rises with length) and
  `link_density` (links per word, as in the spec). `lexical_diversity` keeps
  its raw-TTR meaning for existing plugins. A user metadata module that
  defines either key still overrides it.
- `MetadataAnalyser.outliers()` and `distribution()` take an optional `notes`
  population, and `outliers()` returns the most extreme note first.
- Test-suite quality gates in `validate.sh` and CI: a geist firing gate
  (`--require-geist-firing`), a suite-hygiene scan, and an acceptance-criteria
  evidence check (see the Tests section).

### Changed
- `Note.created` now comes from what the note declares: a frontmatter
  `created:` property (date or datetime), else a date at the start of the file
  name (`2023-09-12.md`, `2023-09-12 Meeting.md`), else the file timestamps as
  before. File timestamps are reset by copying, syncing and `git clone`, so a
  cloned vault looked brand new to age-, anniversary- and season-based geists.
  A declared date replaces the stored one (so correcting `created:` takes
  effect); a timestamp estimate still never moves later. The parser revision
  bump (v5) reprocesses notes once on the next sync; no rebuild is needed.
- `Note.modified` likewise comes from a frontmatter `modified:` property, else
  `updated:`, else the file's mtime, so staleness ("untouched for N days") no
  longer changes when a vault is cloned or synced. A declared `modified:` also
  bounds a timestamp-estimated `created`, so a cloned note is never created
  after its declared last edit. The parser revision bump (v6) reprocesses
  notes once; no rebuild is needed.
- Similarity is measured on meaning only. Stored session embeddings append
  three calendar features (note age, creation season, session season) to the
  384 semantic dimensions; `similarity()`, `batch_similarity()`,
  `neighbours()`, both vector-search backends, clustering, surprisal,
  neighbour churn, stats and drift now compare the 384 semantic dimensions
  only (`geistfabrik.semantic_vectors`). With the calendar features, notes of
  similar age looked more alike (up to +0.07) and "similar" counts shifted
  between sessions on unchanged text. `VaultContext.get_embedding()` returns
  the 384-dimension meaning vector. Stored data is unchanged; no migration.
- `Note.created` is now the earliest of a file's modification, inode-change and
  (where the platform records it) birth time, and re-syncing an edited note no
  longer moves its creation date later. Previously it was `st_ctime`, which on
  Linux and macOS is reset by every write, so edited notes looked brand new to
  age-, anniversary- and season-based geists (BUG-4 in
  `docs/DEEP_AUDIT_REPORT.md`). Migration is automatic: the parser revision
  bump makes the next sync re-derive `created` for every note, keeping the
  earlier of the stored and re-derived values. No rebuild is required, and
  cached semantic embeddings of unchanged notes are kept, so the one-time
  reprocess does not re-embed the vault.
- `Session.compute_embeddings()` and `EmbeddingComputer.compute_temporal_embedding()`
  now share one `combine_embedding()` implementation of the semantic/temporal
  weighting (no change to stored values).
- Removed dead code: `SqliteVecBackend._get_or_create_vec_id`,
  `EmbeddingMetricsComputer._apply_mmr_filtering`, `graph_analysis._are_linked`
  (now `VaultContext.has_link`). The test-only `_surprisal_naive` oracle moved
  from `vault_context.py` into `tests/unit/test_surprisal_churn.py`.

- Development dependency floor raised to `pytest>=8.0`: the geist firing
  plugin uses pluggy's `wrapper=True` hooks, which pytest 7 cannot provide.

### Removed
- `scripts/benchmark_optimizations.py`, `scripts/benchmark_config.py` and
  `scripts/analyze_benchmarks.py`, the 2025 sklearn optimisation study. The
  code no longer reads the `GEIST_*` flags they toggled, so every
  configuration ran the same code. Results stay in
  `docs/SKLEARN_OPTIMIZATION_BENCHMARK.md`; `scripts/profile_geists.py` and
  `benchmarks/perf_before_after.py` cover before/after measurement.

### Fixed
- Forced journal writes now scope cleanup to the writer's generation under
  the database lock. New writes commit a per-date generation with the
  suggestion rows so recovery can restore an earlier edit even when the
  rewritten suggestions are identical or empty. Pending files from older
  versions still use the previous row comparison.
- The plugin timeout ends before the host records success. A deadline during
  status persistence or logging can no longer count the same result twice.
- Same-day creation bursts now order notes by vault-relative path, so
  indexing order no longer changes the result. Bursts over 100 notes keep
  the full count and cite the first 100, within the host's reference limit.
- A block-reference link written with a space before an empty heading marker
  (`[[Note #^id]]`) no longer yields the target `"Note "` with a trailing space;
  re-parsing a rendered link now returns the same link.
- vocabulary_expansion and voice_absence never reached a journal: their
  suggestions named no note, and the quality filter drops those. They now
  name notes: vocabulary_expansion two of the notes nearest the centre (when
  the spread narrowed) or farthest from it (when it widened); voice_absence
  the few notes that do use the missing voice, or one recent note to start
  from.
- Geist text now claims only what the code checks: density_inversion says
  "few of them link to each other" (it checks density below 0.3, not zero
  links), cyclical_thinking describes edits that moved a note away from its
  first recorded version and back (vectors are cached by content), and
  assumption_challenger counts causal markers as whole words in prose
  ("thus" no longer matches "enthusiasm"). question_generator, stub_expander
  and link_density_analyser drop phrasing that `docs/WRITING_GOOD_GEISTS.md`
  lists as anti-patterns.
- `geistfabrik stats` labels the newest note file time "Latest note change";
  it was "Last sync", but no sync time is recorded. The JSON key `last_sync`
  is unchanged. Its "Hubs" summary now counts notes with 10 or more links in
  or out, the same rule as the verbose hub list (it counted outgoing links
  only, so a note ten others link to was listed but not counted), and "info"
  recommendations print with "ℹ" instead of the success tick.
- **Performance (scaling benchmark of every geist, 100 to 10,000 notes and
  pathological notes).** All results are unchanged unless noted:
  - Quadratic text scans that timed out geists or hung vault sync on
    pathological notes are now linear: question extraction on long lines
    without `?`, pattern_finder's URL pattern on long unbroken words,
    sentence splitting over runs of initials, rejoining hard-wrapped
    paragraphs (especially under an unclosed `**`), hypothesis matching on
    run-on sentences, and wikilink parsing on runs of `[` (56 s to over 120 s
    each, now milliseconds).
  - Temporal trajectory helpers use numpy instead of one sklearn call per
    snapshot pair, and drift finders load trajectories with one query
    (cyclical_thinking on 4,000 notes: 5.1 s to 0.4 s).
  - `batch_similarity()` is fully vectorised; matrices above 10,000 pairs read
    but no longer fill the per-pair cache (4000x240: 1.1 s to 0.04 s).
    `surprisal_scores()` and `neighbour_churn()` share one top-k pass;
    `metadata()` reuses the `voice()` cache, so voice analysis runs once per
    note per session; density_inversion uses adjacency sets and one matrix.
  - Clustering: up to 5,000 notes HDBSCAN uses brute-force distances (about
    8x faster than the kd-tree in 384 dimensions; distance ties can reassign
    up to ~0.1% of notes to a different cluster, a one-time change). Cluster
    labelling reuses the session's embedding model and caches label-text
    embeddings in-process; KeyBERT cluster centroids now come from the
    session's whole-note meaning vectors instead of re-encoding truncated
    note text, so labels may shift slightly (cluster_mirror on 4,000 notes
    with the real model: 53 s to 2 s). Clusters are computed once per session before
    cluster geists run, under their own 120 s budget, so a large vault no
    longer makes cluster_mirror time out every session.
- Journal links to a note whose title (H1 or frontmatter `title`) differs
  from its file name were dead in Obsidian, which links by file name:
  `EMBEDDINGS_SPEC.md` titled "Embeddings Specification" was written as
  `[[Embeddings Specification]]`, and clicking it created an empty note.
  `Note.link_text` now links to the file and shows the title
  (`[[EMBEDDINGS_SPEC|Embeddings Specification]]`); notes whose title is their
  file name are unchanged. Link resolution and privacy boundaries accept the
  alias form.
- Links written inside fenced, indented or inline code (Tracery examples
  such as `[[#note#]]`, f-strings like `f"[[{title}]]"`) were stored as real
  links, inflating link counts and inventing hubs. Tags now follow Obsidian's
  rules: `#` must start the text or follow whitespace, and a tag needs a
  non-numeric character, so "PR #30", "#2023", URL fragments and `(#anchor)`
  links are no longer tags. The parser revision bump (v4) reprocesses every
  note once on the next sync; no rebuild is needed and unchanged notes keep
  their cached embeddings.
- A link from a note to itself (`[[#Section]]`, or a note naming its own
  title) made the note its own backlink, so notes with no real connections
  filled `hubs()` and were called "central to your vault". Self-links are no
  longer edges, a repeated link is one edge in `outgoing_links()`, and a note
  whose only links point at itself counts as an orphan.
- `VaultContext.sample(items, k)` returned the input order when `k` was at
  least the number of items, so geists that sampled and then took the first
  few named the same notes, in vault order, every session. It now always
  shuffles (still deterministic per session).
- Tracery geists all used the bare session seed, so geists with the same
  number of templates picked the same template index each day; the seed now
  mixes in the geist id. A Tracery invocation no longer names the same note
  (or note set) twice: repeats are skipped and redrawn, and the five bundled
  geists whose pool equalled their `count` draw from larger pools. The `.ed`
  modifier gives "understood", not "understanded".
- Built-in `word_count` (and the keys derived from it) counted YAML
  frontmatter as words.
- Cluster labels were built from raw note content, so they were named after
  frontmatter keys and dates ("tags daily notes, 2023, 09"); labels now use
  the note body without code, and only words of two or more letters.
- Voice analysis treated code in fences indented under list items, and the
  "I" of "I/O", as first-person writing.
- **Geist intent audit.** Every bundled geist was audited against what it
  claims; suggestion text must now be true of the notes it names. Fixes:
  - anachronism_detector: reports a recent note only when its best old match
    beats its best recent match; real elapsed years ("2 years earlier").
  - antithesis_generator: no longer asserts that a neighbour "seems to
    challenge" a note or that two notes are "dialectically opposed"; it only
    invites writing an antithesis.
  - assumption_challenger: quotes the certain-sounding sentence (whole-word
    markers; "always"/"must be" no longer count) and pairs it only with a
    neighbour that hedges about the same terms.
  - blind_spot_detector: states only the trigger that held ("N days" only past
    180 days); skips stubs as the "opposite" note.
  - bridge_builder: each pair once; pairs sharing a linked note are skipped, so
    "different parts of your vault" is true.
  - burst_evolution: time span from the first snapshot, silent when no note
    changed, ignores future burst days, no "-0.00".
  - claim_harvester, definition_harvester, hypothesis_harvester: whole
    sentences (decimals and "e.g." no longer split them), no bold field labels
    (98.6% of definitions were "**Status**:"-style labels), imperatives, table
    rows, quoted examples or the month "May"; each tries up to 10 notes.
  - columbo: "both connect to" lists only links the two notes share.
  - complexity_mismatch: absolute thresholds (expand: >= 5 backlinks and < 100
    words; simplify: > 1500 words, no links in or out) instead of thresholds
    divided by vault size.
  - concept_cluster: no longer calls a cluster "emerging".
  - convergent_evolution, divergent_evolution: a transient spike or a dip that
    recovered no longer counts; converging pairs must be similar now; mutual
    links reported once. cyclical_thinking: hysteresis (0.6/0.8) and sampling.
  - creation_burst: ignores bulk-import days and days after the session date;
    no longer asks about "today". creative_collision: only loosely related
    pairs (0.15-0.35), without the unchecked "different domains" claim.
  - dialectic_triad: samples a distant note (never reused) and no longer
    claims the two notes are opposites. drift_velocity_anomaly: reports change
    across recorded sessions, not "velocity". concept_drift: names no
    neighbour when the note moved away from all of them.
  - hidden_hub: counts linked notes, "at least 30" when capped, correct
    plurals. island_hopper: hub named once; never proposes a note already
    linked to the cluster.
  - hub_explorer: only notes with >= 3 backlinks are called "central", rotating
    among up to five; no "has grown" claim (`$vault.hubs()` gains
    `min_backlinks`). orphan_connector: rotates among recent orphans.
  - link_density_analyser: "needs more connections" uses resolved links and
    backlinks and states the counts; embeds and self-links are not "too many
    links". metadata_driven_discovery: isolation uses resolved links; drops
    "You understand them"; samples matches. metadata_outlier_detector:
    word-count outliers on a log scale (so "unusually brief" can fire),
    sampled among outliers.
  - pattern_finder: themes are three-word prose phrases (no code, markdown
    syntax, headings or tables; whole-token stopwords).
  - question_generator: no ungrammatical "Why is <title>?" and no doubled
    `?"?`; titles quoted; date notes skipped. what_if: constraint prompts
    name the note they mean ("What if you had to draw [[X]]?", not "draw it"). question_harvester and quote_harvester: no table rows,
    callouts, nested ">" markers, bold labels or stray "**".
  - scale_shifter: whole-word scale terms; a "broader framework" must be more
    abstract and moderately similar; pairs deduplicated.
  - seasonal_patterns: no "consistently" from a single pair, "1 year apart",
    seasonal tags must beat the season's base rate. seasonal_revisit: samples
    every eligible note, not the first three. seasonal_topic_analysis: shares
    the other seasonal geists' seasons, names the anchor note, and describes a
    thread rather than a seasonal pattern.
  - self_and_other: an "I" note needs >= 1 first-person pronoun per 100 words;
    the "no 'we' notes" claim states the true count. voice_absence: counts match
    their sentences; its duplicate "we" question is removed.
  - sentence_variance: ignores tables and headings, splits list items, ranks
    by relative spread. stub_expander: needs >= 1 backlink, ranked by
    backlinks. surprisal: skips near-empty notes and samples the top five.
    temporal_drift: "well-connected" means >= 2 backlinks; scans every stale
    note. todo_harvester: case-sensitive TODO/FIXME/HACK/XXX, no "note:" prose.
    uncertainty_mapper: needs 5 sentences and 80 words, ranks by hedges per 100
    words; "May" and "rather" are not hedges (voice analysis).
  - session_drift no longer points at stored snapshots (none are stored);
    temporal_clustering no longer claims periods are "separate";
    structure_diversity_checker never offers a "mixed" note as a style.
  - perspective_shifter and transformation_suggester: whole sentences;
    transformation_suggester no longer invents history ("Last year, you built
    [[X]]") or counts. temporal_contrast keeps only the template that works
    (the empty future-note pool silenced it every session).
- metadata_outlier_detector's link-density branch never fired on a default
  install because `link_density` was not built-in metadata. It now uses the
  built-in key over notes of at least 50 words, reports counts ("15 links in
  78 words: 19.2 per 100 words vs median 0.0"), and names the most extreme
  outlier rather than the first in vault order.
- metadata_driven_discovery reads vocabulary richness from `root_ttr` instead
  of raw TTR plus a 100-word floor.
- Harvesters (question, quote, todo, definition, claim, hypothesis) deleted
  inline code before extracting, so "flag (`--timeout`, `--count`) wins" was
  quoted as "flag (, ) wins". Inline code is now kept, with its punctuation
  masked during extraction so code still cannot fake a question, TODO or quote.
- Harvesters no longer double quotation marks around text that is already
  quoted (`""A garden is never finished.""`).
- Tracery geists written with YAML block scalars (`- |`) produced nothing:
  the empty-placeholder check treated their trailing newline as an empty
  symbol.
- Tracery parsed `$vault` results as grammar, so a note title containing
  `[key:...]` or `#symbol#` could overwrite saved values or expand symbols.
  Vault data is now inserted verbatim.
- method_scrambler's output depended on `PYTHONHASHSEED` (candidates were
  deduplicated through a set), and so did density_inversion and the graph
  analysis bridges and components: `VaultContext.graph_neighbours()` returned
  a set's order. It now lists outgoing targets then backlinks, in first-seen
  order.
- assumption_challenger called any of a note's 10 nearest notes
  "semantically similar"; the hedging note must now score at least
  `SimilarityLevel.WEAK`.
- Geist journal session notes leaked into suggestions (as the subject, a
  neighbour, a cluster member, a bridge, a "past" note or a link) in
  anachronism_detector, antithesis_generator, assumption_challenger,
  bridge_builder, bridge_hunter, columbo, complexity_mismatch, concept_cluster,
  concept_drift, convergent_evolution, creative_collision, density_inversion,
  dialectic_triad, divergent_evolution, hermeneutic_instability, hidden_hub,
  island_hopper, method_scrambler, on_this_day, question_generator,
  scale_shifter, seasonal_revisit, session_drift, structure_diversity_checker,
  stub_expander and temporal_clustering. `VaultContext.session_embeddings_by_session()`
  also excludes them, so accumulating session notes no longer manufacture a
  "higher vocabulary" trend in vocabulary_expansion.
- Geists that filtered journal notes only after taking the top N (bridge_hunter,
  recent_focus, temporal_drift) went silent once enough session notes existed;
  blind_spot_detector went silent when the most contrarian note was a journal
  note.
- dialectic_triad rendered links as `[[[[Title]]]]` and stored bracketed
  titles in `Suggestion.notes`.
- columbo, concept_cluster and creative_collision emitted duplicate
  suggestions for the same pair or cluster.
- pattern_finder counted a phrase once per occurrence rather than once per
  note, and its clustering depended on `PYTHONHASHSEED`.
- question_generator linked date-collection entries as `[[2024-01-10]]`
  instead of `[[Diary#2024-01-10]]`.
- structure_diversity_checker classified list, code and mixed notes as prose
  unless the optional example structure metadata module was installed.
- recent_focus called unrelated notes "semantically similar" (it now requires
  at least `SimilarityLevel.WEAK`) and could treat a 200-day-old note as recent
  work (recent now means edited within 60 days).
- temporal_clustering labelled periods with wrong, colliding quarter names
  (November 2023 as "Q2-2023"); periods are now labelled by the months they
  span.
- seasonal_revisit announced December notes as "last year's winter" in
  January.
- `VaultContext.unlinked_pairs()` treated a zero-norm embedding as similar to
  everything (NaN similarity passed the threshold check).
- Tracery output with an empty leading or trailing placeholder (for example
  contradictor on an empty vault) was not suppressed.
- `geistfabrik stats` temporal drift reported ~0 for notes that had been
  completely rewritten. It fitted an orthogonal Procrustes rotation between
  the two snapshots on the same few notes it then measured; with far fewer
  notes than the model's 384 dimensions, that rotation absorbed the change.
  Both snapshots come from the same pinned model, so drift is now the plain
  `1 - cosine` between each note's past and current semantic vectors (the
  calendar features are still excluded). In small vaults the "smallest
  changes" list no longer repeats notes already listed as the largest changes.
- metadata_driven_discovery called any short unlinked note a "complex topic
  with few connections", and any short old note a "buried gem" of "rich
  language": the built-in `lexical_diversity` is raw type-token ratio, which
  is about 1.0 for a few distinct words. The geist now counts it as evidence
  only for notes of at least 100 words. The `lexical_diversity` metadata key
  itself is unchanged (still raw TTR, a float in [0, 1]).
- semantic_neighbours could pair one cluster's seed with another cluster's
  neighbours, even listing the seed among its own "neighbours" ("around
  [[Note 1]]: [[Note 0]], [[Note 1]]"): its seed and neighbours each
  re-expanded `#cluster#`. The Tracery engine now supports Tracery's save
  actions (`[key:#symbol#]`, `[key:POP]`, `#[key:#symbol#]other#`), and the
  geist splits one saved cluster. Grammar preflight (shared by loading and
  `geistfabrik validate`) rejects malformed actions, and `validate` no longer
  reports saved keys as undefined symbols.
- note_combinations could pair a note with itself ("combine [[A]] with [[A]]")
  because note1 and note2 were two independent `sample_notes` draws; it now
  splits one pair from the new `$vault.note_pairs(count)` function, and
  abstains on a one-note vault. random_prompts likewise no longer connects a
  concept with itself ("between emergence and emergence").
- cluster_evolution_tracker, metadata_outlier_detector and
  seasonal_topic_analysis put `note.title` into `Suggestion.notes`, so a
  journal entry was referenced by its bare date, which names every journal's
  entry for that date; they now use `note.link_text` (`Journal#date`).
- cluster_evolution_tracker reported every member of a cluster as having
  "migrated" whenever one note joined it, because it compared c-TF-IDF label
  strings (which change with membership). It now matches each previous
  cluster to the current cluster holding most of its members.
- cyclical_thinking required 6 sessions although two cycles need only 5
  snapshots, so a note that cycled twice in 5 sessions was never reported.
- seasonal_topic_analysis looked for winter notes in the coming winter (after
  the session date) for sessions from March on, and its season windows ended
  at midnight at the start of their last day. Each season now resolves to its
  most recent occurrence on or before the session date, through its last day.
- question_harvester glued a heading (or any unpunctuated line before a blank
  line) onto the next question, and harvested list-item questions twice.
- definition_harvester misquoted "X is a Y" and "X is defined as Y"
  definitions as "X is Y".

### Tests
- Real-model, slow and benchmark tests run weekly in `scheduled-tiers.yml`.
  Its first local run caught `test_real_session_embeddings`, which no CI job
  ran and which still expected 387-dimension vectors from the backend.
- Workflows are linted with pinned actionlint, and the release path is checked
  by a dry run of the workflow's own steps instead of literal-line assertions.
- The acceptance verifier fails if the MANUAL criteria count rises (ratchet).
- Acceptance criteria AC-5.3 (write session note), AC-5.6 (multi-day
  sessions), AC-6.6 (Tracery integration with a vault), AC-7.5 (temporal
  geists) and AC-11.3 (E2E) all ran `tests/integration/test_scenarios.py`,
  which under the fast marker filter executed only an empty-vault sync, so the
  gate reported them verified while nothing tested them. New end-to-end
  scenarios drive `geistfabrik invoke --write` on a real vault and read back
  the journal; each criterion (and AC-5.4, previously manual) now names its
  scenario.
- The test `SentenceTransformer` stub is now a bag-of-words embedding, so
  fixtures can make different notes similar by sharing vocabulary; new
  `VaultBuilder` and `tests/fixtures/temporal.py` helpers build pinned-date,
  in-memory vaults with controlled session histories.
- Per-geist tests are rebuilt around designed-to-trigger fixtures: exact output
  caps with more candidates than the cap, threshold boundary pairs, and journal
  exclusion checked in both directions. Tests that could not fail (assertions
  inside loops over empty output, `len <= cap` on output below the cap,
  reimplementations that never imported GeistFabrik, git-history greps) were
  rewritten or removed. New gates keep it that way: every bundled geist must
  produce a suggestion somewhere in the unit lane (`--require-geist-firing`),
  a suite-hygiene scan rejects assertion-free tests, always-true asserts and
  asserts that only run inside loops over possibly-empty output, and the
  acceptance-criteria gate rejects criteria whose pytest target selects
  nothing or is partly deselected.

## [0.11.0] - 2026-09-13

### Fixed
- Session dates now canonicalize to calendar-day midnight and all invocation,
  test, Tracery, context, sampling, and diff paths use the same `YYYYMMDD` seed
  and replay boundary. Preview, write, and replay therefore share one generation
  contract instead of depending on wall-clock time or timezone conversion.
- Temporal trajectory calculations now use a single ordered database join and
  compare only semantic dimensions. Calendar-only feature movement no longer
  produces claims of changed understanding. Temporal geists now describe the
  representation, dispersion, or neighbour-set measurement they actually make
  and ask users to inspect the source notes instead of asserting a mental state.
- Tracery validation and runtime loading now share the same canonical grammar
  preflight, including rejection of vault calls containing unexpanded symbols.
- Geist/session statistics distinguish code from Tracery, configured from
  failure-based disablement, and written journal sessions from preview sessions.
  Invocation summaries likewise separate healthy empty runs, failures, and skips.
- Added privacy-preserving `invoke --explain` counts for geist outcomes, each
  filter stage, and deterministic selection without printing rejected content.
- Vault synchronization now updates stable note paths in place, invalidates only
  current-content semantic caches, and preserves historical session embeddings;
  removed virtual-note paths still cascade cleanly. Synchronizers acquire the
  SQLite writer lock before filesystem discovery and validate the complete scan
  again before committing deletions, rolling back and retrying a changing vault.
  Schema v10 fingerprints exact file identity and nanosecond metadata, so a
  same-path replacement cannot hide behind a preserved coarse modification time.
- Every SQLite writer now owns an explicit transaction, rejects a pre-existing
  transaction, and rolls back failures so another component cannot accidentally
  publish partial work. Expensive embedding inference runs before the write lock,
  with optimistic version validation preventing stale results from overwriting a
  newer concurrent commit.
- sqlite-vec search projections are instance-private, explicitly disposable TEMP
  tables, preventing cross-session replacement and connection-lifetime buildup.
  Sessions now own their backend lifecycle, clean up on command/context exit, and
  safely recreate an explicitly closed backend. Production connections load the
  installed sqlite-vec package with extension loading immediately disabled again;
  TEMP cleanup needs no main-database writer lock. Obsolete durable `vec_search`
  projections are removed only when they match GeistFabrik's exact historical
  schema, without touching stored session embeddings or unrelated virtual tables.
- Embedding metric caches are schema-v9 derived records keyed by exact ordered
  paths, embedding bytes, label inputs, configuration, algorithm, and dependency
  identity. KeyBERT-labelled metrics remain computable but are not persisted
  because the loader does not expose a trustworthy model-artifact identity. Cache
  provenance reads only the bounded text prefix actually consumed by labelers.
- Schema version and structure checks now occur under the same writer lock as
  migration, closing a mixed-version downgrade race. The supported migration
  floor is explicit at v3; frozen v3 and v4 databases preserve durable rows,
  while older versions fail without modification.
- Cosine similarity uses scale-safe float64 normalization, rejects non-finite
  inputs and mismatched shapes, preserves tiny-vector self-similarity, and is
  clamped to its mathematical `[-1, 1]` range.
- Replaced the false database-corruption recovery check with an honest
  fail-without-overwrite contract and documented backup/rebuild recovery limits.
  Added frozen-v3/v4 migration coverage, mid-write rollback fault injection, and an
  actual child-process interruption/recovery test for journal reconciliation.
- CI now binds `uv` to the declared Python matrix interpreter and asserts the
  runtime version, so the full 3.12 lane no longer silently executes on 3.11.
- Project-wide Hypothesis review replaced false-green case, frontmatter, cosine,
  and partial-configuration properties with structured independent oracles that
  cover valid stacked frontmatter, real ASCII case variants, non-unit 384/387-D
  vectors, and every configuration section.
- Pattern Finder now compares notes in bounded similarity batches, eliminating
  the Python 3.12 CI timeout without reintroducing corpus sampling. Its regression
  test deterministically proves that notes beyond the historical 500-note cutoff
  are examined and can produce a suggestion.

### Packaging and release engineering
- Release artifact retention now uses a visible, explicitly scoped work
  directory and stages the smoke-tested wheel and sdist unchanged in a stable
  upload root, avoiding both hidden-path exclusion and nested download layouts.
- Tag CI now retains the canonical package-smoke wheel and sdist, verifies tag,
  source, and artifact version agreement, generates SHA-256 checksums, and
  promotes those exact tested bytes to a GitHub Release after every required
  lane passes. PyPI publication remains an explicit future policy decision.
- Release wheels and source distributions now include the materialized
  Apache-2.0 `all-MiniLM-L6-v2` snapshot as an importlib resource, with
  provenance, checksums, and third-party license notice. Source-checkout and
  online HuggingFace fallback behaviour remains available.
- Added a required isolated package-smoke CI lane covering LFS materialization,
  artifact metadata/content/size, sdist-to-wheel reproducibility, clean wheel
  installation, console entry points, and real inference with empty caches and
  offline mode enforced.
- Consolidated pytest configuration in `pyproject.toml`, added explicit
  `artifact`/`production_model` markers, narrowed model stubbing to the external
  constructor, and made the fast CI/validation dependency, marker, timeout,
  offline, and branch-coverage contracts identical.
- Completed release metadata with MIT licensing, canonical project URLs,
  classifiers and keywords, and constrained supported Python to tested 3.11
  and 3.12. Updated model, offline, testing, and early-adopter documentation.

### Correctness, security, and type safety
- Unified path, title, section, block, and virtual-journal link resolution behind
  one ambiguity-aware index used by graph, filtering, similarity, and statistics
  consumers. Windows separators are normalized for matching and folder
  exclusions while database identities are preserved. Private-path boundaries
  now fail closed across every colliding literal or interpreted alias, and
  transactional resolver snapshots cannot survive a rollback.
- Date-collection parsing now ignores headings inside code, normalizes arbitrary
  YAML tag scalars before SQLite storage, includes parser/configuration identity
  in source fingerprints, preserves anchors, and updates stable virtual entries
  without discarding their historical session rows.
- Plugin loaders now publish modules under loader-private identities and stage
  decorated functions per registry, so concurrent vaults and failed imports
  cannot overwrite or leak one another's module or decorator state. Import
  interruptions and export-resolution failures restore `sys.modules` as well.
  `test-all` reports both code and Tracery load failures in its total.
- Temporal readers consistently exclude sessions after the replay date. Cluster
  computation has one configured implementation, handles small vaults, clears
  stale assignments, and versions persisted labels by algorithm settings.
- Repaired production dispatch of the existing v4–v8 additive SQLite
  migrations without a schema-version bump; future-version and ambiguous
  unversioned databases are rejected without mutation.
- Configuration now loads once from `_geistfabrik/config.yaml`, rejects every
  malformed/unknown field before command side effects, and validates bounded
  numeric, enum, mapping, allowlist, and filtering contracts.
- Journal creation/replacement is containment- and directory-identity-checked,
  serialized by the SQLite write lock, portable when hard links are unavailable,
  durably recoverable after interruption/process death, and exactly mirrored in
  `session_suggestions`.
- Explicit `test` and `test-all` runs exercise and can recover auto-disabled
  geists; normal invocation continues to respect disabled status.
- Code and Tracery geists now share timeout, error, profiling, persistent
  failure, and disable lifecycle behavior; debug timeouts count identically.
- Added bounded YAML, incremental Tracery output/preprocessing limits, Markdown
  file/structure limits, suggestion/session quotas, and managed-path containment
  checks. Custom Python plugins
  remain trusted code, not a sandbox, and hard interruption remains unavailable
  on Windows/non-main threads.
- Added pinned Astral `ty==0.0.69` as an additive whole-project warnings-as-errors
  gate alongside strict mypy, and repaired production/test typing contracts
  without a diagnostic baseline or global ignores.
- CI and local validation now enforce true branch-only coverage with an explicit
  compatible `coverage>=7.7` dependency instead of relying on combined statement
  coverage or a transitive tool version.
- Strengthened false-green tests, removed core-dependency and committed-fixture
  skips, made mtime tests deterministic, and separated benchmarks from the fast
  suite while retaining executable acceptance checks.
- Reconciled maintained guides, examples, status files, and specifications with
  the shipped CLI, Tracery preprocessing rules, bundled-geist configuration,
  clustering defaults, optional dependencies, and source-note-safe persistence
  behavior. Shipped vault-function examples now use the `count` convention,
  return Tracery-safe links, and avoid colliding with built-ins.

### Documentation
- Extended the maintained lessons with the release's durable findings about
  deterministic history boundaries, measured temporal claims, shared
  validation/runtime gates, explicit execution states, and promotion of the
  exact package artifacts tested by CI.

## [0.10.0] - 2026-06-12

### Breaking Changes
- **Pre-1.0 API consistency pass** (geist-facing `VaultContext` API). Custom
  geists must update; bundled geists, examples, and docs are already updated.
  - `note.obsidian_link` → **`note.link_text`** (the property returns link
    *text* without brackets; the old name implied it included them).
  - Result-count parameters are now uniformly **`count`** (were `k`/`limit`):
    `vault.sample(x, k=3)` → `vault.sample(x, count=3)`; likewise `neighbours`,
    `hubs`, `orphans`, `old_notes`, `recent_notes`, `random_notes`,
    `unlinked_pairs`, `recent_session_ids`, `get_cluster_representatives`, and
    the vector backends' `find_similar`/`find_similar_notes`. Descriptive
    params (`min_size`, `min_backlinks`, `candidate_limit`, `min_per_day`) are
    unchanged. `semantic_clusters` keeps `count` (seeds) and adds
    `neighbour_count` (per-seed neighbours).
  - **British spelling**: `graph_neighbors` → `graph_neighbours`,
    `k_hop_neighborhood` → `k_hop_neighbourhood`.
  - **`VaultContext.get_clusters()`** now returns `dict[int, Cluster]` (the
    typed dataclass) instead of `dict[int, dict[str, Any]]`; access fields as
    `cluster.notes`, `cluster.formatted_label`, etc.
  - **Action required**: update custom geists. No database rebuild needed.
- **Schema v8 — `geist_status` table** (persistent per-geist failure tracking).
  - **What changed**: a geist is now disabled after N *consecutive* failures
    (config `geist_execution.max_failures`, default 3), persisted across sessions; a
    successful run resets the count. Previously the counter was in-memory and
    could never reach the threshold.
  - **Action required**: none — additive migration applied automatically.
    Re-enable a disabled geist by fixing it and running
    `geistfabrik test <geist> <vault>`; a successful diagnostic run resets it.
    Normal invocation intentionally skips disabled geists.
- **Schema v7 — `session_embeddings.cluster_label`** column added (additive
  migration; fixes `cluster_evolution_tracker`, which queried a column that
  never existed). No rebuild required.
- **Virtual note title format change**: Fixed virtual note titles to exclude filename prefix
  - **What changed**: Virtual note titles now store ONLY the heading text (e.g., "2024 February 18") instead of the deeplink format (e.g., "Exercise journal#2024 February 18")
  - **Why**: The old format stored "filename#heading" in the title field, causing suggestions to display as `[[Exercise journal#Exercise journal#2024 February 18]]` (double filename prefix)
  - **Correct behaviour**:
    - `note.title` = `"2024 February 18"` (just the heading text)
    - `note.link_text` = `"Exercise journal#2024 February 18"` (property combines them)
    - Suggestions use `[[{note.link_text}]]` = `[[Exercise journal#2024 February 18]]`
  - **Action required**: Users with existing databases showing doubled filenames in virtual note links must rebuild:
    ```bash
    rm -rf <vault>/_geistfabrik/vault.db*
    uv run geistfabrik invoke <vault>
    ```
  - **Impact**: Existing vaults will show incorrect deeplinks (double filename prefix) until database is rebuilt
  - **Test coverage**: Added `test_year_month_day_obsidian_link_format()` integration test to prevent regression
  - **Reference**: Obsidian deeplink syntax: https://help.obsidian.md/Linking+notes+and+files/Internal+links#Link+to+a+heading+in+a+note

### Changed
- **Cluster Labelling**: Enhanced cluster naming with configurable KeyBERT method
  - **New default**: KeyBERT (semantic similarity) replaces c-TF-IDF for cluster labels
  - **Impact**: Cluster names will be more descriptive and semantically coherent
    - Before: "notes, knowledge, system, management" (single keywords)
    - After: "knowledge management systems, evergreen note-taking" (multi-word phrases)
  - **Migration**: Existing users will see different cluster names in new sessions
  - **Revert option**: Set `clustering.labeling_method: tfidf` in config.yaml to use old method
  - **Configuration**:
    ```yaml
    clustering:
      labeling_method: keybert  # or "tfidf" for legacy behaviour
      min_cluster_size: 5
      n_label_terms: 4
    ```
  - **Technical**: KeyBERT uses semantic similarity to cluster centroids vs frequency-based TF-IDF
  - **Performance**: ~0.1s overhead per cluster (measured on 2-cluster test: c-TF-IDF 0.004s, KeyBERT 0.194s)
    - Absolute overhead is minimal (~0.2s for typical session with 2-3 clusters)
    - Quality improvement easily justifies the small time cost
  - **Fallback**: Gracefully falls back to simple labels if sentence-transformers model unavailable

### Removed
- **congruence_mirror geist** - Removed due to scalability issues on large vaults
  - Timed out (60+ seconds) on vaults with 10,000+ notes and hundreds of thousands of links
  - O(L) algorithm processed all links individually causing 891,104 sklearn validation calls
  - Functionality partially covered by bridge_builder (IMPLICIT quadrant) and hidden_hub
  - Specification and historical documentation preserved for reference
  - Later entries in this release section that describe `congruence_mirror`
    optimisation or pre-consistency American API names record work from the
    development cycle that was superseded by this removal/API pass; they are
    historical notes, not current extension guidance.

### Performance
- **June 2026 perf pass** (before/after in `benchmarks/RESULTS_2026-06.md`,
  reproducible via `benchmarks/perf_before_after.py`):
  - `orphans()` O(N·M) → O(N+M) set-difference (the LEFT-JOIN `OR` was
    non-sargable; ~179× on a 6k-note synthetic vault).
  - `filter_diversity`/`filter_novelty` per-pair Python cosine loops →
    BLAS matrix operations (~1281× at S=200); novelty now uses bounded blocks
    across suggestions/history to cap peak memory in long histories.
  - `find_similar` top-k via `argpartition` (13× on the sort step;
    end-to-end is matmul-bound).
  - `island_hopper`, graph `find_bridges`/`detect_structural_holes` batch
    their similarity matrices; `detect_structural_holes` gains a candidate cap.
  - Sync stale-note deletion uses a temp table instead of `NOT IN (?,…)`,
    removing the SQLite variable-count hard cap (>32k notes).
  - Encode threads bounded via `threadpoolctl` instead of global
    `OMP_NUM_THREADS` env mutation at import.
  - `session_embeddings` retention window bounds unbounded DB growth.
- **BIG OPTIMISATION #1**: Fixed O(N²) algorithmic inefficiencies (6 locations)
  - **CRITICAL**: Fixed pattern_finder timeout on large vaults (10k+ notes)
    - Replaced O(N³) list.remove() in nested loops with O(N²) set.remove() (pattern_finder.py:88, 95)
  - Optimised stats command for large vaults:
    - Dict lookup instead of list.index() in vault drift computation (stats.py:591)
    - Dict lookup instead of list.index() in MMR term selection (stats.py:973)
    - Set membership instead of list membership in MMR loop (stats.py:966)
  - Optimised unlinked_pairs for large vaults:
    - Set membership instead of list membership (vault_context.py:619)
  - Added comprehensive unit tests (tests/unit/test_algorithmic_fixes.py)
  - Expected impact: Fixes timeouts on 10k vault, minor ~2-5% overall improvement

- **BIG OPTIMISATION #2**: sklearn vectorization + cache redundant norms (13 locations)
  - **Vectorized operations**: Replaced manual cosine similarity loops with sklearn
    - embeddings.py: cosine_similarity() function and find_similar_notes() batch computation
    - concept_drift.py: sklearn cosine similarity (2 places) + cached drift_vector norm
    - convergent_evolution.py: sklearn for similarity trajectory
    - divergent_evolution.py: sklearn for similarity trajectory
    - session_drift.py: sklearn in _calculate_drift()
  - **Euclidean distance**: Replaced np.linalg.norm with scipy.spatial.distance.euclidean
    - hermeneutic_instability.py: scipy for embedding distance from mean
    - vocabulary_expansion.py: scipy for centroid distance calculations
  - **Cached redundant norm**: Eliminated 5× redundant drift_vector norm in concept_drift.py loop
  - Added comprehensive unit tests (tests/unit/test_sklearn_migration.py)
  - Expected impact: 10-15% speedup on geist execution phase

- **BIG OPTIMISATION #3**: sklearn configuration tuning with benchmarking suite
  - **Optimisation flags**: Three tunable sklearn optimisations for large vaults (10k+ notes)
    - `assume_finite=True`: Skip NaN/inf validation (21% speedup, 23.2s → 19.4s avg)
    - `force_all_finite=False`: Relaxed validation in pairwise operations
    - NumPy array optimisations via environment variables
  - **Benchmarking infrastructure**: Comprehensive test harness for optimisation validation
    - scripts/benchmark_optimizations.py: Test 8 configs × 9 geists = 72 runs
    - scripts/analyze_benchmarks.py: Correctness validation + performance analysis
    - scripts/benchmark_config.py: Shared configuration for consistency
    - MD5 hash validation ensures optimisations don't change results
  - **Results on 10k vault**: All optimisations preserve correctness (identical outputs)
    - opt1_assume_finite: 21% faster overall, 24% faster on antithesis_generator
    - No timeouts with any configuration (120s timeout limit)
    - All configs produce identical suggestion hashes (validated via MD5)
  - **Implementation**: Environment variable configuration in embeddings.py
    - Allows A/B testing different optimisation strategies
    - Safe fallback to conservative defaults
  - See docs/SKLEARN_OPTIMIZATION_BENCHMARK.md for detailed methodology

### Added
- **Reflective lenses framework**: 11 new default geists that use observable
  linguistic and behavioural signals instead of speculative sentiment labels.
  - Code geists: `attention_shift`, `self_and_other`, `sentence_variance`,
    `surprisal`, `temporal_voice`, `this_time_last_year`,
    `uncertainty_mapper`, and `voice_absence`.
  - Tracery geists: `questioning_mind`, `temporal_contrast`, and
    `unexpected_neighbour`.
  - New typed voice analysis (`VoiceMetadata`) measures tense, pronouns,
    questions, hedging, sentence variance, and related structural signals in
    pure Python.
  - New cached `VaultContext` helpers: `voice()`, `surprisal_scores()`, and
    attention-shift/neighbour-churn analysis for reflective geists.
  - New vault functions for Tracery: `past_focused_notes`,
    `future_focused_notes`, `self_focused_notes`, `we_notes`,
    `uncertain_notes`, `questioning_notes`, `surprising_notes`, and
    `attention_shifted_notes`.
  - Comprehensive tests for voice analysis, reflective code geists, reflective
    Tracery geists, vault functions, and surprisal/churn properties.
- **NEW GEISTS**: Two temporal burst geists for detecting creative bursts
  - `creation_burst` - Detects days with 3+ notes created, asks provocative questions about productive moments
  - `burst_evolution` - Tracks how notes from burst days have evolved over time using drift analysis
  - Comprehensive unit tests (tests/unit/test_creation_burst.py, tests/unit/test_burst_evolution.py)
- Vault helper functions for cleaner code patterns:
  - `vault.has_link(a, b)` - Bidirectional link checking (src/geistfabrik/vault_context.py:523-535)
  - `vault.graph_neighbors(note)` - Get notes connected by links (src/geistfabrik/vault_context.py:537-562)
  - `vault.outgoing_links(note)` - Get notes this note links to (src/geistfabrik/vault_context.py:211-228)
- Database migration tests for schema version changes (tests/unit/test_sqlite_persistence.py)
  - Test v5→v6 migration correctness (6 tests)
  - Verify migration idempotency
  - Validate composite index creation
- Performance regression tests (tests/unit/test_performance_regression.py)
  - 8 tests covering caching, indexing, vectorization
  - Prevents future performance regressions
  - Documents optimisation patterns
- Real performance profiling with validated measurements
  - `scripts/profile_congruence_mirror.py` - Profiling script
  - `docs/congruence_mirror_profile_results.json` - Raw performance data
  - All vault sizes (10-1000 notes) meet performance targets with 36-99% headroom
- **DEBUGGING**: Performance instrumentation system with `--debug` flag
  - Function-level profiling using Python's cProfile
  - Detailed performance breakdown for timeouts and slow geists (>80% of timeout)
  - Smart pattern-based suggestions (HDBSCAN clustering, semantic searches, all_notes processing)
  - ProfileStats and GeistExecutionProfile dataclasses for execution tracking
  - Error handling to prevent profiling failures from crashing geist execution
  - See `docs/GEIST_INSTRUMENTATION_DESIGN.md` for complete design
- **PERFORMANCE**: Session-scoped cluster caching (75% speedup for cluster_mirror)
  - Eliminates redundant HDBSCAN clustering within session
  - get_clusters() results cached by min_size parameter
  - get_cluster_representatives() accepts optional clusters parameter
  - cluster_mirror geist optimised: 4 clusterings → 1 clustering
  - Comprehensive performance tests validate optimisation
- **PERFORMANCE (Phase 2)**: Batch note loading infrastructure (OP-6)
  - `vault.get_notes_batch(paths)` loads N notes in 3 queries instead of 3×N
  - Eliminates database query overhead by 66% for batch operations
  - Used by neighbours(), backlinks(), hubs() methods
  - Implementation: src/geistfabrik/vault.py
- **PERFORMANCE (Phase 2)**: neighbours() with return_scores parameter (OP-9)
  - Optional `return_scores=True` returns similarity scores with neighbours
  - Avoids recomputing similarities already computed during k-NN search
  - Type-safe implementation using `@overload` with `Literal` types
  - Used by 5 geists: hidden_hub, bridge_hunter, columbo, bridge_builder, antithesis_generator
  - Eliminates 50-100 redundant similarity computations per session

### Changed
- **PERFORMANCE (Phase 2)**: Single-pass congruence_mirror algorithm (OP-4)
  - Refactored from 4 separate passes to 1 combined pass
  - Before: 60.838s, After: 1.930s on 3406-note vault
  - Actual speedup: 31.5x (97% reduction)
  - Multiplicative effect: single-pass (4x) + cached similarity (3x) + cached links (2x) + batch loading (1.3x)
  - Implementation: src/geistfabrik/default_geists/code/congruence_mirror.py
- **PERFORMANCE (Phase 2)**: Optimised hubs() SQL query (OP-8)
  - Uses JOIN to resolve link targets in SQL instead of Python
  - Eliminates k×3 oversampling pattern
  - Combined with batch loading (OP-6) for maximum efficiency
  - 15-25% faster hub queries
- **PERFORMANCE**: Session-level caching for `vault.notes()` calls
  - Reduces redundant file system operations within same session
  - Cached at VaultContext level for consistency
  - 98.6% reduction in redundant I/O operations
- **PERFORMANCE**: Vectorized similarity matrix computation in stats module
  - Uses `sklearn.metrics.pairwise.cosine_similarity` when available
  - Replaces O(n²) nested loops with vectorized NumPy operations
  - 5.4x speedup for embedding similarity calculations
- **PERFORMANCE**: Optimised graph operations using `itertools.combinations`
  - `concept_cluster` geist now uses combinations instead of nested loops
  - Cleaner code with identical functionality
- Improved orphan query performance with optimised SQL
  - Changed from `NOT IN (subquery)` to `LEFT JOIN` pattern
  - 85.6% faster orphan queries with composite indexing
  - Better query plan and index utilisation
- Refactored 4 geist files to use new helper functions:
  - congruence_mirror.py - outgoing_links() and has_link()
  - density_inversion.py - graph_neighbors()
  - divergent_evolution.py - outgoing_links()
  - method_scrambler.py - outgoing_links()
  - 80-85% reduction in link resolution boilerplate

### Fixed
- Redundant `vault.notes()` calls in 8 geist files:
  - congruence_mirror.py (3 functions)
  - metadata_driven_discovery.py (3 functions)
  - on_this_day.py (1 function)
  - seasonal_revisit.py (1 function)
- Redundant `links_between()` calls in congruence_mirror
  - Now uses `has_link()` helper (eliminates duplicate bidirectional check)
- Line number references in documentation after helper function additions
  - Fixed 14 references across 4 documentation files
  - All references now accurate to actual source code locations

### Documentation
- **NEW**: `docs/PERFORMANCE_OPTIMIZATION_RESULTS.md` - Comprehensive performance optimisation results
  - All Phase 1, 2, and 3 optimisations (OP-1 through OP-9)
  - Measured results: 38-46% session speedup, 86.3% cache hit rate, 69MB memory on 1000-note vault
  - Benchmark summary, cache hit rates, memory usage, testing coverage
  - Replaces and consolidates earlier performance documentation
- **NEW**: `docs/PERFORMANCE_COMPARISON_2025_10_31.md` - Real performance measurements
  - Session execution 16% faster overall (16.8s → 14.1s for 1000 notes)
  - Geist phase 56% faster (4.8s → 2.1s)
  - Similarity computations 5.4x speedup
  - Comprehensive scalability analysis with real data
- **NEW**: `docs/LIST_VS_ITERATOR_ANALYSIS.md` - Memory efficiency analysis
  - Comprehensive analysis of 15 VaultContext methods
  - Memory overhead <100 KB for 10,000-note vault (negligible)
  - Recommendation: Keep lists (better usability, no breaking changes)
- Updated `specs/performance_optimization_spec.md` - All phases marked complete
  - Phase 1, 2, and 3 status: ✅ COMPLETED
  - Includes measured 31.5x speedup for OP-4 (congruence_mirror)
  - Documents 5 geists using OP-9 (return_scores)
- Updated `README_EARLY_ADOPTERS.md` - Added Phase 2 benchmark section
  - Instructions for profiling congruence_mirror and other Phase 2 geists
  - Expected results and reporting template for early adopters
- Updated `specs/VAULT_HELPER_FUNCTIONS_DESIGN.md` to "✅ Implemented" status
- Updated `examples/README.md` with helper function demonstrations
- Updated `STATUS.md` with accurate test counts (513 total, 100% passing)

### Database Schema

#### v6 (2025-10-31)
- Added composite index `idx_links_target_source ON links(target, source_path)`
  - Optimizes orphan detection queries (85.6% faster)
  - Improves LEFT JOIN performance for backlink operations
  - Migration from v5 handled automatically

### Performance
- **Overall session execution**: 16% faster (16.8s → 14.1s)
- **Geist execution phase**: 56% faster (4.8s → 2.1s)
- **Similarity computations**: 5.4x speedup
- **Orphan queries**: 85.6% faster
- **Memory increase**: Minimal (+2MB, <1%)

## [0.9.0] - 2025-10-29

### Added
- Pluggable vector search backend architecture for extensibility
- `SqliteVecBackend` implementation using sqlite-vec extension
- Benchmarking suite for comparing vector search backend performance
- Comprehensive test suite for vector search backends with known-answer tests

### Changed
- Vector search now uses pluggable backend system (default: BruteForceSqliteBackend)
- Improved test coverage and reliability for vector search operations

### Fixed
- Critical bug: corrected cosine distance computation (was using L2 distance)
- macOS SQLite compatibility issues with extension loading
- CI test failures related to sqlite-vec dependency loading
- Replaced `pytest.importorskip` with explicit `SQLITE_VEC_LOADABLE` checks

### Documentation
- Added comprehensive vector search backends documentation
- Updated documentation to reflect v0.9.0 implementation reality

## [0.4.0] - 2025-10-28

### Added
- Date-collection notes support for journal files with date headings
- Year-Month-Day date format support (e.g., "2022 August 8")
- Virtual entry system for notes split from journal files

### Changed
- Optimised date-collection processing to eliminate vault duplication

### Fixed
- Hub explorer variety tests updated for new preprocessing behaviour

## [0.3.0] - 2025-10-27

### Added
- 47 bundled default geists (38 code geists, 9 Tracery geists)
- Comprehensive quality audit and geist writing guide
- Default geists system with auto-loading from package

### Changed
- Expanded default geists from 14 to 45 with quality improvements
- Removed `--examples` flag; all geists now bundled by default
- Moved example geists to learning materials (not for installation)

### Fixed
- Integration tests updated to use bundled default geists
- Test file paths corrected to reference bundled geists

### Documentation
- Updated documentation to emphasize bundled defaults over examples
- Added default geists specification with implementation status

## [0.2.0] - 2025-10-25

### Added
- Tracery vault function pre-population for deterministic sampling
- Comprehensive unit tests for all Tracery geists
- Metadata inference failure tracking
- Centralized configuration module for magic numbers
- CLI validation command for geist verification

### Changed
- Deterministic geist execution using config file order
- Standardised on `count` parameter (removed `suggestions_per_invocation`)
- Made Note objects hashable for cleaner deduplication

### Fixed
- Unhashable type errors in method_scrambler and density_inversion geists
- Type conversion for Tracery function arguments
- Non-deterministic test failures
- Missing type parameters for mypy --strict compliance

### Documentation
- Added comprehensive technical codebase audit (38 findings)
- Added CI validation guide to prevent build failures
- Added post-mortem analysis for PR #30 CI failures
- Added critical development workflow section to CLAUDE.md

## [0.1.0] - 2025-10-21

### Added
- Core vault layer with SQLite persistence and incremental sync
- Embedding computation using sentence-transformers (all-MiniLM-L6-v2)
- Temporal embeddings combining semantic and temporal features
- VaultContext providing rich execution environment for geists
- Tracery grammar support for declarative geist authoring
- Metadata inference system with extensible modules
- Vault functions registry for Tracery integration
- Filtering pipeline (boundary, novelty, diversity, quality checks)
- Session journal output with block IDs for linking
- CLI with multiple invocation modes (default, full, single geist, replay)
- Test suite with comprehensive unit and integration tests
- Pre-commit hooks (ruff linting/formatting, YAML validation)
- Bundled sentence-transformers model for offline use

### Features
- 14 initial code geists demonstrating diverse suggestion patterns
- Support for both code geists (Python) and Tracery geists (YAML)
- Deterministic randomness based on date seed
- Read-only vault access (never destructive)
- Local-first architecture (no network required)
- Three-dimensional extensibility (metadata, functions, geists)

### Documentation
- Complete technical specification (~1500 lines)
- Design philosophy and vision documents
- Tracery research and implementation notes
- Architecture diagram
- Early adopters README
- Testing summary and results
- Contributing guidelines

[unreleased]: https://github.com/adewale/geist_fabrik/compare/v0.11.0...HEAD
[0.11.0]: https://github.com/adewale/geist_fabrik/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/adewale/geist_fabrik/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/adewale/geist_fabrik/compare/v0.4.0...v0.9.0
[0.4.0]: https://github.com/adewale/geist_fabrik/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/adewale/geist_fabrik/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/adewale/geist_fabrik/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/adewale/geist_fabrik/releases/tag/v0.1.0
