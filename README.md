# GeistFabrik

[![Test](https://github.com/adewale/geist_fabrik/actions/workflows/test.yml/badge.svg)](https://github.com/adewale/geist_fabrik/actions/workflows/test.yml)

**A Python-based divergence engine for Obsidian vaults**

GeistFabrik (German for "spirit factory") generates creative suggestions through both code and Tracery grammars. It's a tool for thought that acts as a muse, not an oracle - offering provocative "What if...?" questions rather than prescriptive answers.

Inspired by Gordon Brander's work on tools for thought.

## Status

**Version**: 0.11.0 (Beta)
**Default Geists**: 45 (42 code + 3 Tracery) _[programmatically verified]_
**Tests**: `./scripts/validate.sh` passing (unit, integration, acceptance)
**Progress**: Feature-complete, release-candidate quality

See [STATUS.md](STATUS.md) for detailed implementation status and test results, and [examples/README.md](examples/README.md) for comprehensive examples.

## Features

### Core Functionality
✅ **Vault Management**: Parse Obsidian vaults with incremental sync
✅ **Date-Collection Notes**: Automatically split journal files into virtual entries
✅ **Semantic Search**: 384-dim embeddings via sentence-transformers
✅ **Temporal Embeddings**: Compare content representations across dated snapshots
✅ **Graph Operations**: Orphans, hubs, backlinks, unlinked pairs
✅ **Geist Execution**: Safe Python and Tracery grammar execution
✅ **Filtering Pipeline**: Boundary, quality, novelty, and diversity checks
✅ **Session Notes**: Generates linkable journal entries with suggestions
✅ **Stats Command**: Comprehensive vault health diagnostics and metrics
✅ **CLI**: Full command-line interface with multiple invocation modes

### Three-Dimensional Extensibility
✅ **Metadata Inference**: Add custom note properties via Python modules
✅ **Vault Functions**: Create reusable query functions with `@vault_function`
✅ **Code Geists**: Full Python with VaultContext API
✅ **Tracery Geists**: Declarative YAML grammars with vault functions

### Performance
✅ **Batch Operations**: Optimised for vaults with 100+ notes
✅ **Incremental Sync**: Only reprocesses changed files
✅ **Query Optimisation**: Sub-second semantic search
✅ **Batch Embeddings**: 15-20x faster than naive implementation

## Quick Start

### Installation

GeistFabrik supports Python 3.11 and 3.12. Release wheels include the
all-MiniLM-L6-v2 snapshot, adding about 88 MB to the installed footprint (plus
Python dependencies), so normal wheel installs work without a model download.

```bash
# Clone the current release candidate (Git LFS materialises the bundled model).
# A public PyPI wheel has not been published yet.
git lfs install
git clone https://github.com/adewale/geist_fabrik.git
cd geist_fabrik
uv sync --extra vector-search

# Install pre-commit hooks (for contributors)
uv run pre-commit install

# Run the canonical fast tests
MARKERS="not slow and not benchmark and not artifact and not production_model"
uv run pytest tests/unit tests/integration -m "$MARKERS"

# Installed-wheel users call the console script directly
geistfabrik --help
# Source contributors may prefix CLI examples with: uv run
```

### First Run

```bash
# Initialise a vault (creates _geistfabrik directory structure)
geistfabrik init /path/to/your/vault

# This automatically configures 45 bundled default geists:
# • 42 code geists (temporal_drift, assumption_challenger, creation_burst, surprisal, etc.)
# • 3 Tracery geists (contradictor, hub_explorer, what_if)

# Preview suggestions (no journal or source-note writes; managed state is updated)
geistfabrik invoke /path/to/your/vault

# Write suggestions to journal (creates session note)
geistfabrik invoke /path/to/your/vault --write

# View your session note at:
# /path/to/your/vault/geist journal/YYYY-MM-DD.md

# Check vault health and statistics
geistfabrik stats /path/to/your/vault

# Get detailed stats with verbose mode
geistfabrik stats /path/to/your/vault --verbose

# Export stats as JSON for scripting
geistfabrik stats /path/to/your/vault --json
```

Session statistics distinguish indexed sessions (including previews and test
runs) from sessions with persisted suggestions. The reported suggestion
average uses only the latter. Geist totals classify code and Tracery defaults
separately and apply both configuration and persistent auto-disable state.

### Try on Sample Vault (Risk-Free)

Test GeistFabrik on our sample vault before using your own:

```bash
# After installation, try on sample vault
uv run geistfabrik init testdata/kepano-obsidian-main
uv run geistfabrik invoke testdata/kepano-obsidian-main --write

# View results
cat "testdata/kepano-obsidian-main/geist journal/$(date +%Y-%m-%d).md"

# Clean up when done
rm -rf testdata/kepano-obsidian-main/_geistfabrik
rm -rf testdata/kepano-obsidian-main/"geist journal"
```

This is the **safest way** for early adopters to explore GeistFabrik without touching their personal vaults.

**Note**: 45 default geists work immediately - no installation needed!

## Privacy & Data Safety

**What GeistFabrik stores (all locally):**
- Note titles, content, links, and tags → SQLite database (`_geistfabrik/vault.db`)
- Semantic embeddings (384-dim vectors) → SQLite database
- Generated suggestions → Session notes in `geist journal/`

**What the GeistFabrik engine does not do:**
- ❌ Modify or delete your original notes (source-note access is read-only)
- ❌ Send note content, embeddings, usage data, or analytics to external servers
- ❌ Require an internet connection once the embedding model is present
- ❌ Write outside its managed `_geistfabrik/` and `geist journal/` paths

`--force` can replace an existing managed session journal. Model bootstrap may
contact HuggingFace only under the explicitly documented fallback below, and
installed Python plugins are outside these engine guarantees.

**Your vault remains yours.** All processing happens locally using sentence-transformers for embeddings.

**Extensibility & trust.** GeistFabrik's power comes from running *your* Python:
custom geists, metadata-inference modules, and vault functions you place under
`_geistfabrik/`. GeistFabrik executes that code with your normal user
permissions. The engine itself never modifies your source notes, but a plugin
you install is ordinary Python and can do anything your account can - so **only
run a vault whose `_geistfabrik/` code you trust** (treat opening someone
else's vault like running their script). `geistfabrik validate` also *executes*
a geist's import-time code to check it loads, so it is not a safe way to
inspect untrusted code.

**Enforcing offline mode.** Official release wheels bundle the
`sentence-transformers/all-MiniLM-L6-v2` snapshot and load it through package
resources. Source clones use the Git LFS snapshot in `models/`; run
`git lfs pull` if those files are pointers. If neither local copy is usable,
the default online mode falls back to HuggingFace. Set `GEISTFABRIK_OFFLINE=1`
(or `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`) to prohibit that fallback
and fail loudly instead. The model is Apache-2.0 licensed; provenance and
checksums are recorded in `models/all-MiniLM-L6-v2/NOTICE`.

## Uninstalling GeistFabrik

To completely remove GeistFabrik from your vault:

```bash
# Delete GeistFabrik data
rm -rf /path/to/vault/_geistfabrik

# Delete session notes (optional - you may want to keep these)
rm -rf /path/to/vault/"geist journal"
```

**That's it!** Your original notes are completely untouched.

**What gets removed:**
- `_geistfabrik/vault.db` - Embeddings and metadata
- `_geistfabrik/geists/` - Your geists (code and Tracery)
- `_geistfabrik/metadata_inference/` - Metadata modules
- `_geistfabrik/vault_functions/` - Vault functions
- `geist journal/` - Session notes (optional)

**What stays:**
- ✅ All your original notes (100% unchanged)

## Usage

### Basic Invocation

```bash
# Default: preview without a journal write; sync/cache state is still persisted
uv run geistfabrik invoke ~/my-vault

# Write suggestions to journal
uv run geistfabrik invoke ~/my-vault --write

# Compare to recent sessions
uv run geistfabrik invoke ~/my-vault --diff

# Full mode: All filtered suggestions (no sampling)
uv run geistfabrik invoke ~/my-vault --full --write

# No filter: Raw output from all geists (no filtering or sampling)
uv run geistfabrik invoke ~/my-vault --no-filter --write

# Single geist only
uv run geistfabrik invoke ~/my-vault --geist temporal_drift

# Multiple geists
uv run geistfabrik invoke ~/my-vault --geists temporal_drift,creative_collision

# Replay specific date
uv run geistfabrik invoke ~/my-vault --date 2025-01-15

# Quiet mode (only show suggestions)
uv run geistfabrik invoke ~/my-vault --quiet

# Verbose mode (detailed output)
uv run geistfabrik invoke ~/my-vault --verbose

# Debug mode (performance profiling and diagnostics)
uv run geistfabrik invoke ~/my-vault --debug

# Explain execution outcomes, per-stage rejections, and final selection counts
uv run geistfabrik invoke ~/my-vault --explain

# Test a geist during development
uv run geistfabrik test my_geist ~/my-vault --date 2025-01-15

# Debug geist timeouts with performance profiling
uv run geistfabrik test my_geist ~/my-vault --timeout 60 --debug

# Test all geists
uv run geistfabrik test-all ~/my-vault
```

### Understanding Filtering Modes

GeistFabrik has three invocation modes that control filtering and sampling:

**Default mode** (recommended for daily use):
- Applies 4-stage filtering (boundary, quality, novelty, diversity)
- Samples ~5 suggestions
- Balanced output

**Full mode** (`--full`):
- Applies 4-stage filtering (boundary, quality, novelty, diversity)
- Returns ALL filtered suggestions (no sampling)
- Good for seeing everything that passed quality checks
- Typical output: 10-50 suggestions depending on vault size

**No filter mode** (`--no-filter`):
- Skips filtering pipeline entirely
- Returns raw output from all geists
- Maximum output volume
- Typical output: 20-200+ suggestions depending on vault size and geist count
- ⚠️ May include low-quality or redundant suggestions

Example outputs for a 100-note vault:
- Default: ~5 suggestions
- `--full`: ~30 suggestions (after filtering)
- `--no-filter`: ~150 suggestions (raw, unfiltered)

### Working with Session Notes

When using `--write`, session notes are created at:
```
<vault>/geist journal/YYYY-MM-DD.md
```

Session notes:
- Contain filtered suggestions with block IDs (`^g20250120-001`)
- Are fully linkable and embeddable like any Obsidian note
- Record the selected geist output and invocation mode
- Support deterministic replay when the date, vault contents, configuration,
  retained suggestion history, and model artifact are unchanged

`--diff` compares against the 60 days before the requested session date, so a
historical replay never consults later sessions or the current wall clock.
`--explain` reports which geists produced output, completed healthily with no
output, failed, or were skipped; it also shows aggregate rejection counts for
each filter and the number left unselected. The explanation itself never prints
executor error contents or rejected suggestion text; detailed failures require
`--verbose` or `--debug`.

## Configuration

GeistFabrik's configuration file controls which geists run and in what order:

```
<vault>/_geistfabrik/config.yaml
```

### Key Configuration Features

**Execution Order**: Geists execute in the order they appear in `config.yaml`.
The shared `VaultContext` RNG is seeded from the calendar date, so code geists
that draw from it observe that order. Each Tracery geist owns a separate engine
seeded from the same date mixed with its geist id. Reproducibility therefore requires the same date,
ordered configuration, vault snapshot, retained history, and model artifact;
preview and write use the same generation path.

For `creation_burst`, notes created on the same day are ordered by full
vault-relative path, including virtual note paths. The prompt counts every
eligible note on the chosen day. It displays up to eight names and attaches
the first 100 references. Rewrite reporting uses those cited notes. This
can change citation order relative to older indexes that used insertion order.

**Enable/Disable Geists**: Set any geist to `false` to disable it:
```yaml
default_geists:
  temporal_drift: true   # enabled
  creative_collision: false  # disabled
```

**Custom Geists**: When you create custom geists, they're automatically added to the config file (enabled by default). You can then reorder or disable them as needed.

**See [docs/example_config.yaml](docs/example_config.yaml) for a comprehensive example** showing all 45 default geists with descriptions and configuration tips.

### Cluster Labelling

GeistFabrik uses semantic clustering to group related notes and generate descriptive labels. You can choose between two labelling methods:

```yaml
clustering:
  labeling_method: keybert  # or "tfidf"
  min_cluster_size: 5       # minimum notes per cluster
  n_label_terms: 4          # number of terms in label
```

**Labelling Methods**:
- **keybert** (default): Uses semantic similarity to cluster centroids for more coherent, conceptual labels. Supports 1-3 word phrases.
- **tfidf**: Frequency-based keyword extraction. Faster and more deterministic, focuses on term frequency within clusters.

**Note**: KeyBERT requires the sentence-transformers model (~90MB). If unavailable, it falls back to simple labels.

### Date-Collection Notes (Journal Files)

GeistFabrik automatically detects and splits journal files with multiple date-based entries into individual virtual notes:

```markdown
## 2025-01-15
Had an insight about [[PKM Systems]] today...

## 2025-01-16
Followed up on yesterday's thoughts. Created [[New Project Idea]].

## 2025-01-17
Implemented the first prototype...
```

This single file becomes three virtual entries that can be individually linked, searched, and referenced:
- `Daily Journal.md/2025-01-15`
- `Daily Journal.md/2025-01-16`
- `Daily Journal.md/2025-01-17`

**Supported Date Formats**: ISO (2025-01-15), US (01/15/2025), EU (15.01.2025), Long (January 15, 2025), Year-Month-Day (2025 January 15), and more.

**Configuration**:
```yaml
date_collection:
  enabled: true
  min_sections: 2        # Minimum H2 headings required
  date_threshold: 0.5    # Minimum fraction that must be dates
  exclude_files: []      # Patterns to exclude (e.g., 'Templates/*')
```

**See**: [specs/JOURNAL_FILES.md](specs/JOURNAL_FILES.md) for complete documentation, usage guide, and examples.

### Vector Search Backends

GeistFabrik supports pluggable vector search backends for semantic similarity:

**In-Memory Backend** (default):
- Fast for small-medium vaults (100-1000 notes)
- No additional dependencies beyond core requirements
- Loads all embeddings into RAM

**SQLite-Vec Backend** (optional):
- Better for large vaults (5000+ notes)
- Native SQL vector operations
- Installed release: `python -m pip install "geistfabrik[vector-search]"`
- Source checkout: `uv sync --extra vector-search`

**Configuration**:
```yaml
vector_search:
  backend: in-memory  # or "sqlite-vec"
```

**Both backends provide identical functionality** - they're tested for parity and return the same results. Choose based on your vault size and performance needs.

**See**:
- [specs/VECTOR_SEARCH_BACKENDS_SPEC.md](specs/VECTOR_SEARCH_BACKENDS_SPEC.md) - Technical specification
- [scripts/BENCHMARKS.md](scripts/BENCHMARKS.md) - Performance benchmarks and recommendations

## Extending GeistFabrik

GeistFabrik provides three ways to extend functionality. See [examples/README.md](examples/README.md) for detailed guides.

### 1. Metadata Inference

Add custom note properties by creating modules in `_geistfabrik/metadata_inference/`:

```python
# complexity.py
def infer(note, vault):
    """Add complexity metrics to notes."""
    words = note.content.split()
    unique_words = set(words)

    return {
        "reading_time_minutes": len(words) / 200,
        "lexical_diversity": len(unique_words) / len(words) if words else 0,
        "sentence_count": note.content.count('.') + note.content.count('!'),
    }
```

Access in code geists via `vault.metadata(note)`:
```python
def suggest(vault):
    # Type-token ratio is ~1.0 for any short note, so only trust it on
    # notes long enough for it to mean something.
    complex_notes = [n for n in vault.notes()
                     if vault.metadata(n).get("word_count", 0) >= 100
                     and vault.metadata(n).get("lexical_diversity", 0) > 0.7]
    return [...]
```

### 2. Vault Functions

Create reusable query functions in `_geistfabrik/vault_functions/`:

```python
# questions.py
from geistfabrik import vault_function

@vault_function("find_questions")
def find_question_notes(vault, count=5):
    """Find notes with questions in title or content."""
    questions = [n for n in vault.notes() if '?' in n.title or '?' in n.content]
    return [f"[[{note.link_text}]]" for note in vault.sample(questions, count)]

@vault_function("by_complexity")
def notes_by_complexity(vault, threshold=0.7):
    """Find notes above complexity threshold."""
    notes = [n for n in vault.notes()
             if vault.metadata(n).get("lexical_diversity", 0) > threshold]
    return [f"[[{note.link_text}]]" for note in notes]
```

Use in Tracery geists:
```yaml
type: geist-tracery
id: question_prompt
tracery:
  origin: "Consider: #question#"
  question: "$vault.find_questions(1)"
```

### 3. Geists

#### Code Geists
Create Python geists in `_geistfabrik/geists/code/`:

```python
# temporal_drift.py
"""Find stale but important notes."""

def suggest(vault):
    from geistfabrik import Suggestion

    old_notes = vault.old_notes(count=20)
    backlinks_map = {n: len(vault.backlinks(n)) for n in old_notes}
    important_old = sorted(backlinks_map.items(), key=lambda x: x[1], reverse=True)[:5]

    suggestions = []
    for note, backlink_count in important_old:
        metadata = vault.metadata(note)
        age_days = metadata.get("age_days", 0)

        suggestions.append(Suggestion(
            text=f"Consider revisiting [[{note.link_text}]] ({backlink_count} backlinks, {age_days} days old)",
            notes=[note.link_text],
            geist_id="temporal_drift"
        ))

    return suggestions
```

#### Tracery Geists
Create YAML geists in `_geistfabrik/geists/tracery/`:

```yaml
type: geist-tracery
id: my_collisions
description: Pair two different notes for a creative collision

tracery:
  # Expand one pair and save it, so both halves come from the same draw
  # (two separate sample_notes calls can pick the same note twice).
  origin: "#[pair:#pairs#]template#"
  template: "What if you combined #pair.split_seed# with #pair.split_neighbours#?"
  pairs: "$vault.note_pairs(3)"
```

## Architecture

### Two-Layer Design

**Layer 1: Vault** (`vault.py`, `embeddings.py`)
- Read-only access to Obsidian vault
- SQLite persistence for notes, links, tags
- Incremental sync (only processes changed files)
- Temporal embedding computation and storage

**Layer 2: VaultContext** (`vault_context.py`)
- Rich query API for geists
- Semantic search and graph operations
- Deterministic random sampling
- Metadata inference integration
- Vault function registry

### Data Flow

```
Vault Files → Vault.sync() → SQLite Database
                                    ↓
                            Session.compute_embeddings()
                                    ↓
                            VaultContext (with metadata & functions)
                                    ↓
                            Geists execute → Suggestions
                                    ↓
                            Filtering Pipeline
                                    ↓
                            Session Note Output
```

### Key Design Principles

1. **Muses, not oracles** - Provocative, not prescriptive
2. **Questions, not answers** - "What if...?" not "Here's how"
3. **Sample, don't rank** - Avoid preferential attachment
4. **Intermittent invocation** - User-initiated, not continuous
5. **Local-first** - Bundled-model operation needs no network; offline flags prohibit fallback
6. **Deterministic randomness** - Same calendar date and unchanged inputs yield the same output
7. **Never destructive** - Engine writes only managed DB/journal state, not source notes
8. **Extensible at every layer** - Python extensions are trusted code, not sandboxed

### Technologies

**Core Dependencies**:
- `sentence-transformers` (≥3.0.0) - Local embedding computation with all-MiniLM-L6-v2 model
- `scikit-learn`, `scipy`, `threadpoolctl` - Clustering, similarity and thread limits
- `pyyaml` (≥6.0) - YAML parsing for configuration and Tracery geists
- Python 3.11 or 3.12 standard library (SQLite, pathlib, etc.)

**Tracery Grammar**:
- Custom implementation included (no external dependency)
- Compatible with standard Tracery syntax
- Extended with `$vault.*` function calls for dynamic content

**Optional Dependencies**:
- `sqlite-vec` - For large vaults (5000+ notes) using SQLite-Vec backend
- `scikit-dimension`, `vendi-score` - For extended stats metrics (auto-detected)

## Examples

The examples/ directory contains learning materials demonstrating extension patterns.
The metadata and vault-function examples can be copied into a vault to try them;
the geist examples are reference implementations (not bundled) of the graph
extension API, the `MetadataAnalyser` API and Tracery save actions.

### Metadata Inference Modules
- **complexity.py** - Add complexity metrics to notes
- **structure.py** - Analyze note structure patterns
- **temporal.py** - Compute temporal metadata properties

### Code Geist Examples
- **load_bearing_bridge.py** - Find notes that carry important bridge roles
- **metadata_outlier_detector.py** - Demonstrate the `MetadataAnalyser` API
- **path_length_anomaly.py** - Surface unexpectedly distant graph paths
- **structural_hole_detector.py** - Demonstrate structural-hole graph analysis

### Tracery Geist Examples
- **note_combinations.yaml** - `$vault.note_pairs()` split from one saved pair
- **semantic_neighbours.yaml** - The cluster pattern (`$vault.semantic_clusters()`)
- **transformation_suggester.yaml** - Every Tracery modifier

### Vault Functions
- **contrarian.py** - Find contrarian perspectives without shadowing the bundled function
- **questions.py** - Find notes containing questions

See [examples/README.md](examples/README.md) for detailed documentation.

## Documentation

### Getting Started
- **[examples/README.md](examples/README.md)** - Comprehensive extension guide
- **[docs/example_config.yaml](docs/example_config.yaml)** - Configuration reference with all 45 default geists
- **[STATUS.md](STATUS.md)** - Detailed implementation status

### Deep Dives
- **[docs/TEMPORAL_EMBEDDINGS_EXAMPLES.md](docs/TEMPORAL_EMBEDDINGS_EXAMPLES.md)** - Temporal embeddings explained with examples
- **[docs/TRACERY_COMPARISON.md](docs/TRACERY_COMPARISON.md)** - Historical Tracery design comparison

### Development
- **[CONTRIBUTING.md](CONTRIBUTING.md)** - Development setup and workflow
- **[CLAUDE.md](CLAUDE.md)** - AI development guidelines
- **[docs/CI_STRATEGY_ANALYSIS.md](docs/CI_STRATEGY_ANALYSIS.md)** - CI/CD troubleshooting

### Specifications
- **[specs/](specs/)** - Complete technical specification documents

## Performance

Optimised for vaults with 100+ notes and 100+ geists:

- **Vault loading**: ~3-5s for 1000 notes (vs 72s naive)
- **Embedding computation**: Batch processing with GPU support
- **Incremental sync**: Only reprocesses changed files
- **Query optimisation**: Batch loading eliminates N+1 queries
- **Memory efficient**: Streaming where possible

### Recent Performance Improvements (June 2026)

**Session-level caching**: `vault.notes()` now caches results per session, eliminating redundant filesystem operations when geists query the note list multiple times.

**Vectorized similarity computations**: Embedding similarity calculations now use `sklearn.metrics.pairwise.cosine_similarity` with vectorized NumPy operations, replacing O(n²) nested loops. **Estimated 50-70% speedup** for stats commands and similarity-heavy geists.

**Optimised database queries**:
- Orphan queries now use `LEFT JOIN` instead of `NOT IN` subqueries
- New composite index `idx_links_target_source` for backlink operations
- Supported schema migrations from v3 through v10 apply automatically; v9
  discards only unverifiable derived metric-cache rows, while v10 adds exact
  source fingerprints for reliable incremental synchronization

**Code quality improvements**: Updated 8 geist files to cache `vault.notes()` calls before loops, reducing API call overhead and improving maintainability.

See [CHANGELOG.md](CHANGELOG.md) for complete details.

### Debugging Performance Issues

When geists timeout or run slowly, use the `--debug` flag to enable detailed performance profiling:

```bash
# Debug a timeout during normal invocation
uv run geistfabrik invoke ~/my-vault --debug

# Debug a specific geist with extended timeout
uv run geistfabrik test cluster_mirror ~/my-vault --timeout 60 --debug
```

**Debug output includes**:
- Top 10 most expensive operations with timing breakdown
- Function call counts and per-call averages
- Percentage of total execution time
- Pattern-based suggestions for optimisation

**Example diagnostic output**:
```
✗ cluster_mirror timed out after 30.000s

Top expensive operations:
  1. sklearn.cluster.HDBSCAN.fit     2.891s (57.8%)  1 calls
  2. stats.get_cluster_labels        0.401s ( 8.0%)  1 calls
  3. cosine_similarity               0.305s ( 6.1%)  3 calls

Total accounted: 4.123s (82.5%)

Suggestions:
  → HDBSCAN clustering took 2.9s - consider caching results or reducing min_size
  → get_clusters took 3.5s - clustering is expensive, consider caching
  → Test with longer timeout: geistfabrik test cluster_mirror <vault> --timeout 60 --debug
```

For more details, see [docs/GEIST_INSTRUMENTATION_DESIGN.md](docs/GEIST_INSTRUMENTATION_DESIGN.md).

## Development

### Setup for Development

```bash
# Install pre-commit hooks (prevents committing code that fails CI)
uv run pre-commit install

# This installs hooks that run before each commit:
# - Ruff linting (catches style issues like line length)
# - Ruff formatting (auto-formats code)
# - ty type checking
# - Trailing whitespace removal
# - YAML validation
# - Large file detection
# - Unused database table detection
```

**Important**: Pre-commit hooks will **block commits** that fail linting. For example:
```bash
$ git commit -m "Add feature"
ruff (legacy alias)......................................................Failed
- hook id: ruff
- exit code: 1

E501 Line too long (112 > 100)
```

This prevents CI failures by catching issues locally before you push.

### Running Tests

```bash
# Full fast validation (canonical CI commands and branch-coverage gate)
./scripts/validate.sh

# Unit tests only, without artifact or production-model lanes
uv run pytest tests/unit -m "not slow and not benchmark and not artifact and not production_model"

# Integration tests only, with the same fast-lane selection
uv run pytest tests/integration -m "not slow and not benchmark and not artifact and not production_model"

# Build, inspect, install, and run real offline inference from the wheel
./scripts/test_wheel.sh

# Type checking
uv run mypy src/ --strict

# Run full validation (same checks as CI)
./scripts/validate.sh
```

### Project Structure

```
geist_fabrik/
├── src/geistfabrik/          # Core library
│   ├── models.py             # Data structures (Note, Suggestion, Link)
│   ├── schema.py             # SQLite database schema
│   ├── vault.py              # Vault management and sync
│   ├── markdown_parser.py    # Markdown parsing utilities
│   ├── embeddings.py         # Embedding computation
│   ├── vault_context.py      # Rich query API
│   ├── metadata_system.py    # Metadata inference
│   ├── function_registry.py  # Vault functions
│   ├── geist_executor.py     # Geist execution
│   ├── tracery.py            # Tracery grammar engine
│   ├── filtering.py          # Suggestion filtering
│   ├── journal_writer.py     # Session note generation
│   ├── config.py             # Configuration management
│   ├── cli.py                # Command-line interface
│   └── __init__.py           # Package exports
├── tests/                    # Test suite (see STATUS.md for details)
├── examples/                 # Extension examples (geists, metadata modules, vault functions)
├── testdata/                 # Sample vault for testing
└── specs/                    # Design specifications
```

## Roadmap to 1.0

Remaining release polish:
- [x] Enhanced error messages and debugging
- [x] Performance profiling for 1000+ note vaults
- [x] Additive migration system for schema changes
- [ ] Comprehensive user tutorials
- [ ] API documentation

The checked-in fixtures are sufficient for correctness and performance tests,
but not for measuring whether suggestions are useful to vault owners. See the
[local utility evaluation readiness note](docs/UTILITY_EVALUATION.md) for the
evidence still needed.

## Contributing

Contributions welcome! Please:
1. Read [CLAUDE.md](CLAUDE.md) for development guidelines
2. Install pre-commit hooks: `uv run pre-commit install` (blocks bad commits)
3. Run the canonical fast unit/integration lanes shown above
4. Check types: `uv run mypy src/ --strict`
5. Validate before pushing: `./scripts/validate.sh`
6. Follow existing code style

## License

MIT License - See [LICENSE](LICENSE) for details

## Acknowledgments

Inspired by Gordon Brander's work on tools for thought and the philosophy of "muses, not oracles."

---

**Note**: This is beta software approaching 1.0. Core functionality is feature-complete and well-tested. The system is ready for adventurous users who want to extend their Obsidian vaults with creative suggestion engines.

### Correctness and security limits

Configuration is loaded authoritatively from `<vault>/_geistfabrik/config.yaml` before the database or plugins are opened. Existing malformed configuration fails closed. `geist_execution.timeout` is limited to 1–3600 seconds, `geist_execution.max_failures` to 1–100, and `session.default_suggestions`/`--count` to 1–1000.

YAML inputs are size-, depth-, node-, and alias-bounded. Tracery grammars also have fixed practical symbol/rule/output/operation limits and `count` is limited to 1–100. Runtime results are capped at 100 suggestions per geist and 1000 per session, with fixed text/note-field quotas before embedding or persistence. Code and Tracery geists share timeout and persistent failure accounting. Hard wall-clock interruption uses multiplexed POSIX `SIGALRM` on the main thread; Tracery has additional cooperative limits. Custom Python geists, metadata modules, and vault functions remain trusted arbitrary code and are **not sandboxed** or portably forcibly stopped on Windows.

Markdown sources and managed `_geistfabrik`/journal paths are resolved and checked for vault containment. Escaping or broken symlinks, Markdown files over 16 MiB, and structurally dense notes above fixed link/tag/date-section quotas are skipped/rejected. Journal commits also check managed-directory identity and use descriptor-relative replacement on supported POSIX systems. These checks reduce accidental path escape but are not an OS-level sandbox against a malicious concurrent local process; Windows lacks an equivalent stdlib hardening primitive.

These hardening and packaging changes are included in version 0.11.0.

### Derived topics

Normal vault sync extracts local topic labels without changing authored notes or
tags. Inspect with `geistfabrik topics /path/to/vault --note '[[My Note]]' --json`,
or query exact topic memberships through VaultContext/Tracery. See
[topic behavior and constraints](docs/TOPICS.md) and
[verification status](docs/TOPICS_VERIFICATION.md).
