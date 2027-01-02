"""VaultContext - Rich execution context for geists."""

import heapq
import json
import logging
import random
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import (
    TYPE_CHECKING,
    Any,
    Literal,
    Protocol,
    TypeVar,
    overload,
)

import numpy as np

from .clustering_analysis import Cluster, format_cluster_label
from .config import SEMANTIC_DIM
from .embeddings import Session
from .evidence_identity import evidence_was_seen
from .execution_timeout import GeistTimeoutError, execution_deadline, is_execution_timeout
from .journal_paths import geist_journal_prefixes, is_geist_journal_path
from .lexical_index import lexical_excerpt
from .metadata_system import MetadataLoader
from .models import Link, Note, NoteLinkIndex
from .note_graph import NoteGraph
from .semantic_vectors import decode_meaning_vector
from .session_time import session_seed
from .source_eligibility import SourceEligibility
from .sqlite_transaction import owned_transaction
from .topics import TopicIndex, TopicState, TopicTag
from .vault import Vault
from .vector_math import SCORE_BLOCK_BYTES, UnitRows, _threshold
from .vector_search import InMemoryVectorBackend
from .voice_analysis import VoiceMetadata, compute_voice
from .word_burst_analysis import WordBurstDiagnostics, WordBurstFinding, analyze_word_bursts

logger = logging.getLogger(__name__)

#: Up to this many notes, HDBSCAN uses brute-force distances (see get_clusters).
BRUTE_HDBSCAN_MAX_NOTES = 5000

#: Budget for computing a session's clusters before geists run (warm_clusters).
CLUSTERING_TIMEOUT_SECONDS = 120

T = TypeVar("T")

#: batch_similarity() reads and fills the per-pair session cache only for
#: matrices up to this many pairs (100 x 100). Above it, per-pair Python
#: bookkeeping cost ~25x the matrix multiply (1.1 s against 0.04 s for a
#: 4000 x 240 matrix) and filled the cache with ~1M pairs (~150 MB) that
#: nothing reads again.
_BATCH_SIMILARITY_CACHE_PAIR_LIMIT = 10_000

_TASK_PATTERN = re.compile(r"^\s*[-*+]\s+\[[ xX]\]", re.MULTILINE)
_COMPLETED_TASK_PATTERN = re.compile(r"^\s*[-*+]\s+\[[xX]\]", re.MULTILINE)

if TYPE_CHECKING:
    from .function_registry import FunctionRegistry


class MetadataProvider(Protocol):
    """Metadata inference surface consumed by ``VaultContext``."""

    def infer_all(self, note: Note, vault: "VaultContext") -> tuple[dict[str, Any], list[str]]:
        """Infer metadata and return failed module identifiers."""
        ...


def _clip_similarity(score: float) -> float:
    """Clip similarity score to valid [0, 1] range.

    Handles floating-point precision errors that can cause scores slightly
    outside the valid range due to numpy/sklearn version differences.

    Args:
        score: Raw similarity score

    Returns:
        Clipped score in [0.0, 1.0] range
    """
    return max(0.0, min(1.0, score))


@dataclass
class ChurnResult:
    """Result of neighbour churn analysis for a single note.

    Attributes:
        churn: 1 - Jaccard(old neighbours, new neighbours), in [0, 1]
        departed: Neighbour paths present then, absent now (sorted)
        arrived: Neighbour paths absent then, present now (sorted)
    """

    churn: float
    departed: list[str]
    arrived: list[str]


def _jaccard_churn(old: set[str], new: set[str]) -> float:
    """Compute Jaccard churn between two neighbour sets.

    churn = 1 - |old ∩ new| / |old ∪ new|, defined as 0.0 when both
    sets are empty. Symmetric, and always in [0, 1].

    Args:
        old: Historical neighbour paths
        new: Current neighbour paths

    Returns:
        Churn value in [0.0, 1.0]
    """
    union = old | new
    if not union:
        return 0.0
    return 1.0 - len(old & new) / len(union)


def _prepared_topk(prepared: UnitRows, k: int) -> np.ndarray:
    """Exact stable neighbours, excluding only the query's own row."""
    found = prepared.nearest_indices(prepared, k + 1)
    # Keep rank order and drop only self, including when other directions tie.
    valid = found != np.arange(len(prepared))[:, None]
    ranks = np.cumsum(valid, axis=1)
    return np.asarray(found[valid & (ranks <= k)].reshape(len(prepared), k))


def _neighbour_sets_from_indices(paths: list[str], topk_idx: np.ndarray) -> dict[str, set[str]]:
    """Map each path to the set of paths at its top-k neighbour indices."""
    return {path: {paths[j] for j in row} for path, row in zip(paths, topk_idx)}


def _topk_neighbour_sets(matrix: np.ndarray, paths: list[str], k: int) -> dict[str, set[str]]:
    """Compute top-k cosine neighbour path sets for every row of a matrix.

    k is capped at N - 1; exact cutoff ties preserve row order.

    Args:
        matrix: (N, d) embedding matrix; row i corresponds to paths[i]
        paths: Note paths, one per matrix row
        k: Number of neighbours per note

    Returns:
        Dictionary mapping each path to the set of its top-k neighbour paths
    """
    n = matrix.shape[0]
    if n == 0 or k <= 0:
        return {path: set() for path in paths}

    k_eff = min(k, n - 1)
    if k_eff <= 0:
        return {path: set() for path in paths}

    return _neighbour_sets_from_indices(paths, _prepared_topk(UnitRows(matrix), k_eff))


def _surprisal_from_topk(
    paths: list[str], prepared: UnitRows, topk_idx: np.ndarray, block_size: int = 1024
) -> dict[str, float]:
    """Surprisal for every row, given its top-k neighbour indices.

    centroid = normalise(mean of the top-k rows) (zero-norm guarded);
    surprisal = 1 - row · centroid, clipped to [0.0, 2.0].
    """
    scores: dict[str, float] = {}
    n = len(paths)
    rows = max(
        1,
        min(
            block_size,
            SCORE_BLOCK_BYTES // (8 * max(1, prepared.values.shape[1]) * max(1, topk_idx.shape[1])),
        ),
    )
    for start in range(0, n, rows):
        end = min(start + rows, n)
        centroids = UnitRows(prepared.values[topk_idx[start:end]].mean(axis=1))
        surprisal = np.clip(1.0 - prepared._view(start, end).paired(centroids), 0.0, 2.0)

        for offset in range(end - start):
            scores[paths[start + offset]] = float(surprisal[offset])

    return scores


def _surprisal_blocked(
    embeddings: dict[str, np.ndarray], k_neighbours: int, block_size: int = 1024
) -> dict[str, float]:
    """Canonical surprisal with certified neighbours and bounded score tiles.

    Equal scores preserve sorted path order. Centroids average prepared rows
    in neighbour rank order, then use the shared canonical paired kernel.
    block_size bounds centroid materialization, separately from score tiles.
    """
    if k_neighbours < 1 or len(embeddings) < k_neighbours + 1:
        return {}
    paths = sorted(embeddings)
    prepared = UnitRows(np.stack([embeddings[path] for path in paths]))
    topk_idx = _prepared_topk(prepared, k_neighbours)
    return _surprisal_from_topk(paths, prepared, topk_idx, block_size)


class VaultContext:
    """Rich execution context for geists.

    This class wraps a Vault with intelligence and utilities, providing
    semantic search, graph operations, metadata access, and deterministic
    randomness. This is what geists actually receive.
    """

    def word_bursts(self) -> list[WordBurstFinding]:
        """Lexical episodes up to this session's date, with explicit provenance."""
        diagnostics = WordBurstDiagnostics()
        limit = execution_deadline()
        # Leave room for source binding, excerpts and the executor's own cleanup.
        deadline = (
            None if limit is None else limit - min(5.0, max(0.0, limit - time.monotonic()) / 4)
        )
        try:
            findings = analyze_word_bursts(
                self.vault,
                end_day=self.session.date.date(),
                diagnostics=diagnostics,
                deadline=deadline,
            )
        except GeistTimeoutError as exc:
            if not is_execution_timeout(exc):
                raise
            # An unexpectedly expensive batch rolls back. Prior committed progress
            # remains resumable; a supported optional workload is not a broken plugin.
            self.record_deferred(
                "word_burst",
                "analysis exceeded this execution budget; retry or increase the budget; "
                "prior committed progress is retained",
            )
            return []
        self.deferred_analyses.discard("word_burst")
        if diagnostics.reason == "in_progress":
            self.record_deferred("word_burst", diagnostics.explanation())
            return []
        self.record_diagnostic("word_burst", diagnostics.explanation())
        return findings

    def record_diagnostic(self, geist_id: str, message: str) -> None:
        """Keep a geist's explanation alongside this invocation's results."""
        self.execution_diagnostics[geist_id] = message

    def record_deferred(self, geist_id: str, message: str) -> None:
        """Report resumable work separately from an absence of evidence."""
        self.deferred_analyses.add(geist_id)
        self.record_diagnostic(geist_id, message)

    def word_burst_excerpt(self, note: Note, term: str) -> str | None:
        """Current visible wording for a lexical comparison, never historical text."""
        return lexical_excerpt(
            self.read(note), term, include_quotes=self.vault.config.lexical_analysis.include_quotes
        )

    def evidence_seen(self, geist_id: str, key: str) -> bool:
        """Avoid spending a generation slot on an already saved observation."""
        return self.filtering_enabled and evidence_was_seen(
            self.db, geist_id, key, self.session.date.date().isoformat()
        )

    def __init__(
        self,
        vault: Vault,
        session: Session,
        seed: int | None = None,
        metadata_loader: MetadataProvider | None = None,
        function_registry: "FunctionRegistry | None" = None,
        filtering_enabled: bool = True,
    ):
        """Initialise vault context.

        Args:
            vault: Vault instance
            session: Session with embeddings computed
            seed: Random seed for deterministic operations. If None, use date-based seed.
            metadata_loader: Optional metadata inference loader
            function_registry: Optional function registry for vault functions
        """
        self.vault = vault
        self._journal_prefixes = geist_journal_prefixes(vault.vault_path)
        self.filtering_enabled = filtering_enabled
        self.session = session
        self.db = vault.db
        self.execution_diagnostics: dict[str, str] = {}
        self.deferred_analyses: set[str] = set()
        boundary = vault.config.filtering
        self.source_eligibility = SourceEligibility(
            tuple(boundary.exclude_paths) if boundary.boundary_enabled else (),
            root=vault.vault_path,
        )

        # Keep explicit journal lookup available without feeding a saved
        # session back as evidence for a subsequent suggestion.
        self._citation_sources = SourceEligibility(
            (*self.source_eligibility.exclude_paths, *self._journal_prefixes)
        )

        # Deterministic randomness
        if seed is None:
            # Use session date as seed for determinism
            seed = session_seed(session.date)
        self.rng = random.Random(seed)

        # Function registry (for extensibility)
        self._functions: dict[str, Callable[..., Any]] = {}
        self._function_registry = function_registry

        # Cache for notes (performance optimisation)
        self._all_notes_cache: list[Note] | None = None
        self._notes_cache: list[Note] | None = None
        self._link_index: NoteLinkIndex | None = None
        self._full_link_index: NoteLinkIndex | None = None
        self._link_graph: NoteGraph | None = None

        # Cache for metadata
        self._metadata_cache: dict[str, dict[str, Any]] = {}

        # Cache for clusters (performance optimisation - keyed by min_size)
        self._clusters_cache: dict[tuple[int, str, int], dict[int, Cluster]] = {}
        self._persisted_cluster_key: tuple[int, str, int] | None = None

        # Cache for similarity scores (performance optimisation - keyed by note path pair)
        self._similarity_cache: dict[tuple[str, str], float] = {}

        # One largest ranked prefix per query, shared by both return formats.
        # Missing note slots remain in rank order so smaller requests agree.
        self._neighbours_cache: dict[str, tuple[int, list[tuple[Note | None, float]]]] = {}

        # Cache for graph_neighbours (performance optimisation - keyed by note_path)
        self._graph_neighbours_cache: dict[str, list[Note]] = {}

        # Cache for read() content (OPTIMISATION #2 - session-scoped)
        self._read_cache: dict[str, str] = {}

        # Cache for surprisal scores (session-scoped - keyed by k_neighbours)
        self._surprisal_cache: dict[int, dict[str, float]] = {}

        # Cache for neighbour churn (session-scoped - keyed by (since_days, k))
        self._churn_cache: dict[tuple[int, int], dict[str, ChurnResult]] = {}

        # Current-epoch top-k neighbour index shared by surprisal_scores() and
        # neighbour_churn() (session-scoped - keyed by k), over the sorted
        # user paths and normalised matrix built once per session
        self._current_prepared: tuple[list[str], UnitRows] | None = None
        self._prepared_snapshot: tuple[dict[str, int], UnitRows] | None = None
        self._current_topk_cache: dict[int, np.ndarray] = {}

        # Cache for typed voice metadata (session-scoped - keyed by note path)
        self._voice_cache: dict[str, VoiceMetadata] = {}

        # Metadata loader for extensible metadata inference
        self._metadata_loader = metadata_loader

        # Track metadata inference errors
        self.metadata_errors: dict[str, list[str]] = {}  # note_path -> list of failed module names

        # Vector search backend (delegated from session)
        self._backend = session.get_backend()

        # Share immutable raw buffers with the in-memory backend. Native
        # backends keep their own search engine and use one CPU snapshot here.
        self._embeddings: dict[str, np.ndarray] = {}
        if isinstance(self._backend, InMemoryVectorBackend):
            self._embeddings = dict(self._backend.embeddings)
        else:
            cursor = vault.db.execute(
                "SELECT note_path, embedding FROM session_embeddings WHERE session_id = ?",
                (session.session_id,),
            )
            for note_path, embedding_bytes in cursor:
                self._embeddings[note_path] = decode_meaning_vector(embedding_bytes)
        # Every vault-wide lookup shares this eligible population: templates
        # are scaffolding, privacy boundaries protect excluded writing, and
        # session journal notes are the engine's own output.
        self._user_embeddings: dict[str, np.ndarray] = {
            path: vec
            for path, vec in self._embeddings.items()
            if self._idea_source_allowed(path)
            and not is_geist_journal_path(path, self._journal_prefixes)
        }

    # Direct vault access (delegated)

    def references_allowed(self, targets: list[str]) -> bool:
        """Check complete evidence before a geist bounds its rendered references."""
        return self._citation_sources.references_allowed(self._all_notes_link_index(), targets)

    def _idea_source_allowed(self, path: str) -> bool:
        """Use physical source identity even for virtual date-collection notes."""
        index = self._all_notes_link_index()
        return self.source_eligibility.allows(path, index.sources.get(path))

    def _all_notes(self) -> list[Note]:
        """Every synced note, including session journal notes (cached).

        Only link resolution needs these: a user's link to a journal note must
        resolve to it rather than to some other note of the same name.
        """
        if self._all_notes_cache is None:
            self._all_notes_cache = self.vault.all_notes()
        return self._all_notes_cache

    def notes(self) -> list[Note]:
        """Get eligible user ideas (cached for the session).

        Session journal notes under ``geist journal/`` are excluded here and
        from every other vault-wide lookup (neighbours, backlinks, outgoing
        links, hubs, orphans, recent/old notes, random notes, unlinked pairs,
        clusters, surprisal, churn, embeddings), so geists never mistake the
        engine's own output for the user's writing. Templates and configured
        boundary exclusions are also excluded from idea queries, including
        explicit lookups. ``get_note()`` and ``resolve_link_target()`` still
        return a session journal note when asked for it explicitly.

        Returns:
            List of eligible non-journal notes
        """
        if self._notes_cache is None:
            self._notes_cache = [
                note
                for note in self._all_notes()
                if not is_geist_journal_path(note.path, self._journal_prefixes)
                and self._idea_source_allowed(note.path)
            ]
        return self._notes_cache

    def notes_excluding_journal(self) -> list[Note]:
        """Same as ``notes()``, which already excludes session journal notes.

        Kept for geists and plugins written before journal exclusion moved
        into VaultContext itself.
        """
        return self.notes()

    def journal_notes(self) -> list[Note]:
        """Get the engine's own session notes under ``geist journal/``.

        Every other vault-wide lookup leaves these out. Use this only when a
        geist deliberately reasons about past sessions.
        """
        return [
            note
            for note in self._all_notes()
            if is_geist_journal_path(note.path, self._journal_prefixes)
        ]

    def get_note(self, path: str) -> Note | None:
        """Get specific note by path.

        Args:
            path: Note path

        Returns:
            Note or None if not found
        """
        if not self._idea_source_allowed(path):
            return None
        return self.vault.get_note(path)

    def _topic_index(self) -> TopicIndex:
        return TopicIndex(
            self.vault.db,
            self.vault.config.filtering.exclude_paths,
            journal_prefixes=self._journal_prefixes,
            root=self.vault.vault_path,
        )

    def _topic_path(self, note: Note | str) -> str:
        if isinstance(note, Note):
            return note.path
        target = note.strip()
        if target.startswith("[[") and target.endswith("]]"):
            target = target[2:-2].split("|", 1)[0]
        resolved = self.vault.get_note(target) or self.vault.resolve_link_target(target)
        if resolved is not None:
            return resolved.path
        if (
            not target.endswith(".md")
            and self._topic_index().state(target + ".md").status == "error"
        ):
            return target + ".md"
        return target

    def topics_for_note(self, note: Note | str) -> list[TopicTag]:
        """Derived labels with source evidence; incomplete extraction raises."""
        index = self._topic_index()
        with index.read_snapshot():
            return index.tags(self._topic_path(note))

    def topic_state(self, note: Note | str) -> TopicState:
        """Distinguish complete empty extraction from pending/error/exclusion."""
        index = self._topic_index()
        with index.read_snapshot():
            return index.state(self._topic_path(note))

    def notes_for_topic(self, topic: str) -> list[Note]:
        """Source notes for an exact conservative topic identity, in path order."""
        index = self._topic_index()
        with index.read_snapshot():
            paths = index.paths(topic)
            loaded = self.vault.get_notes_batch(paths)
            return [note for path in paths if (note := loaded[path]) is not None]

    def topic_catalog(self) -> list[tuple[str, int]]:
        """Alphabetical topic identities and eligible membership counts."""
        return self._topic_index().catalog()

    def _derived_topic_metadata(self, path: str) -> dict[str, Any]:
        index = self._topic_index()
        with index.read_snapshot():
            state = index.state(path)
            return {
                "derived_topics_status": state.status,
                "derived_topics": (
                    [tag.key for tag in index.tags(path)] if state.status == "complete" else None
                ),
            }

    def get_embedding(self, path: str) -> np.ndarray | None:
        """Get the embedding vector for a note by path.

        Args:
            path: Note path

        Returns:
            Embedding array or None if not found. The array is a READ-ONLY
            view over the cached buffer (np.frombuffer) shared with every
            other caller this session - in-place mutation raises ValueError
            by design. Call .copy() if you need a writable array.
        """
        return self._embeddings.get(path) if self._idea_source_allowed(path) else None

    def get_all_embeddings(self) -> dict[str, np.ndarray]:
        """Get all session embeddings as a path-to-embedding dictionary.

        Returns:
            Dictionary mapping note paths to embedding arrays. The arrays are
            READ-ONLY views shared with every other caller this session (see
            get_embedding); call .copy() before mutating.
        """
        return self._user_embeddings

    def link_index(self) -> NoteLinkIndex:
        """Resolve graph identities among the user's notes (no geist journal).

        Journal notes are left out of the index, not just out of results:
        session notes are named YYYY-MM-DD, like many daily notes, and an
        index that contained both would make the user's ``[[2025-01-15]]``
        ambiguous and leave it unresolved.
        """
        if self._link_index is None:
            self._link_index = NoteLinkIndex.from_notes(self.notes())
        return self._link_index

    def _all_notes_link_index(self) -> NoteLinkIndex:
        """Index over every note, journal included, for explicit lookups."""
        if self._full_link_index is None:
            self._full_link_index = NoteLinkIndex(
                self.db.execute("SELECT path,title,is_virtual,source_file,entry_date FROM notes")
            )
        return self._full_link_index

    def resolve_link_target(self, target: str, source_path: str | None = None) -> Note | None:
        """Resolve a wiki-link target to a Note.

        Resolution follows NoteLinkIndex: exact path, path plus ``.md``, then
        title/basename aliases (a bare date in a journal prefers that
        journal's entry; ambiguous names stay unresolved). The user's notes
        are tried first; a session journal note resolves only when no user
        note matches.

        Args:
            target: Link target (path or title)
            source_path: Path of the linking note, for source-local resolution

        Returns:
            Note or None if not found
        """
        # The user's notes win; only a target that names no user note falls
        # back to the journal, so an explicit link to a session note resolves.
        if not self.source_eligibility.references_allowed(
            self._all_notes_link_index(), [target], source_path
        ):
            return None
        path = self.link_index().resolve(target, source_path)
        if path is None:
            path = self._all_notes_link_index().resolve(target, source_path)
        return self.get_note(path) if path is not None else None

    def read(self, note: Note) -> str:
        """Read note content.

        Args:
            note: Note to read

        Returns:
            Note content
        """
        # Check cache first (OPTIMISATION #2 - session-scoped)
        if note.path in self._read_cache:
            return self._read_cache[note.path]

        # Get content and cache it
        content = note.content
        self._read_cache[note.path] = content
        return content

    # Semantic search

    @overload
    def neighbours(
        self, note: Note, count: int = 10, return_scores: Literal[False] = False
    ) -> list[Note]: ...

    @overload
    def neighbours(
        self, note: Note, count: int = 10, *, return_scores: Literal[True]
    ) -> list[tuple[Note, float]]: ...

    def neighbours(
        self, note: Note, count: int = 10, return_scores: bool = False
    ) -> list[Note] | list[tuple[Note, float]]:
        """Find k semantically similar notes, optionally with similarity scores.

        Uses session-scoped caching for performance. Many geists query neighbours
        for the same notes (e.g., hub notes, recently modified notes), so caching
        eliminates redundant vector searches across all geists in a session.

        Performance: return_scores=True avoids recomputing similarities that were
        already computed during the neighbour search (OP-9).

        Args:
            note: Query note
            count: Number of neighbours to return
            return_scores: If True, return (Note, score) tuples; if False, just Notes

        Returns:
            List of similar notes, or list of (note, score) tuples, sorted by
            similarity descending
        """
        found = self.neighbours_many([note], count=count)[0]
        if return_scores:
            return found
        return [item for item, _score in found]

    def neighbours_many(
        self, notes: Sequence[Note], count: int = 10
    ) -> list[list[tuple[Note, float]]]:
        """Batch independent queries, sharing score and note-loading work.

        Both neighbours() return formats share these cached results. A larger
        cached search also answers smaller requests without scoring again.
        """
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError("neighbour count must be an integer")
        if count <= 0:
            return [[] for _ in notes]
        result: dict[str, list[tuple[Note, float]]] = {}
        pending: dict[str, np.ndarray] = {}
        for note in notes:
            if not self._idea_source_allowed(note.path):
                result[note.path] = []
                continue
            cached = self._neighbours_cache.get(note.path)
            if cached is not None and cached[0] >= count:
                result[note.path] = [
                    (item, score) for item, score in cached[1][:count] if item is not None
                ]
                continue
            try:
                pending[note.path] = self._backend.get_embedding(note.path)
            except KeyError:
                result[note.path] = []
        if pending:
            excluded_count = len(self._embeddings) - len(self._user_embeddings)
            searches = self._backend.find_similar_batch(
                np.stack(list(pending.values())), count=count + 1 + excluded_count
            )
            ranked = {
                path: [
                    (other, _clip_similarity(score))
                    for other, score in matches
                    if other != path and other in self._user_embeddings
                ][:count]
                for path, matches in zip(pending, searches)
            }
            loaded = self.vault.get_notes_batch(
                list(
                    dict.fromkeys(other for matches in ranked.values() for other, _score in matches)
                )
            )
            for path, matches in ranked.items():
                ranked_notes = [(loaded.get(other), score) for other, score in matches]
                self._neighbours_cache[path] = (count, ranked_notes)
                result[path] = [(item, score) for item, score in ranked_notes if item is not None]
        return [list(result[note.path]) for note in notes]

    def similarity(self, a: Note, b: Note) -> float:
        """Calculate semantic similarity between two notes.

        Uses session-scoped caching for performance. Multiple geists often
        compute similarity for the same pairs (e.g., linked notes), so caching
        eliminates redundant computation across all geists in a session.

        Args:
            a: First note
            b: Second note

        Returns:
            Cosine similarity (0-1)
        """
        # Create order-independent cache key (similarity is symmetric)
        sorted_paths = sorted([a.path, b.path])
        cache_key: tuple[str, str] = (sorted_paths[0], sorted_paths[1])

        # Check cache first
        if cache_key in self._similarity_cache:
            return self._similarity_cache[cache_key]

        # Compute and cache
        try:
            similarity_score = self._backend.get_similarity(a.path, b.path)
            # Clip to [0, 1] range (handle floating-point precision errors)
            similarity_score = _clip_similarity(similarity_score)
        except KeyError:
            similarity_score = 0.0

        self._similarity_cache[cache_key] = similarity_score
        return similarity_score

    def batch_similarity(self, notes_a: list[Note], notes_b: list[Note]) -> np.ndarray:
        """Calculate semantic similarity between two sets of notes (cache-aware).

        Computes all pairwise similarities between notes_a and notes_b using
        vectorised matrix operations. Values already in the session-scoped
        similarity cache are always returned as cached, so a pair scores the
        same here as in similarity().

        Performance characteristics:
        - Up to 10,000 pairs: cache-aware. 100% cache hits are O(N×M) dict
          lookups with no embedding access; otherwise one vectorised matrix,
          and the missing pairs are added to the cache.
        - Larger matrices: one vectorised matrix plus an overlay of whatever
          the cache already holds (O(min(cache, N×M))). These pairs are not
          added to the cache: per-pair bookkeeping dominated large matrices.

        OPTIMISATION #3: Use this instead of nested similarity() calls:

        Before (O(N×M) individual calls):
            for a in notes_a:
                for b in notes_b:
                    sim = vault.similarity(a, b)

        After (O(1) batch operation, cache-aware):
            similarities = vault.batch_similarity(notes_a, notes_b)
            # similarities[i, j] = similarity between notes_a[i] and notes_b[j]

        Args:
            notes_a: First set of notes
            notes_b: Second set of notes

        Returns:
            Matrix of shape (len(notes_a), len(notes_b)) where element [i, j]
            is the cosine similarity between notes_a[i] and notes_b[j]
        """
        if not notes_a or not notes_b:
            return np.array([]).reshape(0, 0)

        paths_a = [note.path for note in notes_a]
        paths_b = [note.path for note in notes_b]
        cache = self._similarity_cache
        pair_count = len(paths_a) * len(paths_b)

        if pair_count > _BATCH_SIMILARITY_CACHE_PAIR_LIMIT:
            # Large matrix: one vectorised computation. Per-pair cache
            # bookkeeping is skipped (it dominated big matrices); pairs
            # already cached are still overlaid, so every value equals what
            # the per-pair path returns.
            result = self._similarity_matrix(paths_a, paths_b)
            self._overlay_cached_similarities(result, paths_a, paths_b)
            return result

        # Small matrix: cache-aware, as individual similarity() calls are.
        # Phase 1: read every pair already in the session cache.
        keys = [[(a, b) if a <= b else (b, a) for b in paths_b] for a in paths_a]
        result = np.zeros((len(paths_a), len(paths_b)))
        needs_computation = np.ones((len(paths_a), len(paths_b)), dtype=bool)
        for i, row in enumerate(keys):
            for j, key in enumerate(row):
                cached = cache.get(key)
                if cached is not None:
                    result[i, j] = cached
                    needs_computation[i, j] = False

        # If fully cached, return immediately (fast path)
        if not needs_computation.any():
            return result

        # Phase 2: compute the whole matrix in one vectorised operation, then
        # Phase 3: fill and cache the pairs that were missing.
        similarity_matrix = self._similarity_matrix(paths_a, paths_b)
        for i, j in zip(*np.nonzero(needs_computation)):
            value = similarity_matrix[i, j]
            result[i, j] = value
            cache[keys[i][j]] = value

        return result

    def _similarity_matrix(self, paths_a: list[str], paths_b: list[str]) -> np.ndarray:
        """Cosine similarity matrix of two path lists, clipped to [0, 1].

        A path with no session embedding contributes a zero row (similarity
        0.0 with everything), matching similarity()'s KeyError fallback.
        """
        matrix = self._prepared_paths(paths_a).cosine(self._prepared_paths(paths_b))
        np.clip(matrix, 0.0, 1.0, out=matrix)
        return matrix

    def _prepared_paths(self, paths: Sequence[str]) -> UnitRows:
        """Share one validated snapshot across all semantic consumers."""
        self._backend._ensure_open()
        if isinstance(self._backend, InMemoryVectorBackend):
            return self._backend.prepared_rows(paths)
        # Native backends keep their search engine; CPU reductions reuse the
        # already-loaded session snapshot instead of issuing per-note SQL reads.
        if getattr(self, "_prepared_snapshot", None) is None:
            embeddings = getattr(self, "_embeddings", None)
            if embeddings is None:
                return UnitRows(np.stack([self._embedding_or_zeros(path) for path in paths]))
            order = list(embeddings)
            width = (
                len(embeddings[order[0]]) if order else getattr(self._backend, "dim", SEMANTIC_DIM)
            )
            rows = [embeddings[path] for path in order] + [np.zeros(width)]
            self._prepared_snapshot = (
                {path: i for i, path in enumerate(order)},
                UnitRows(np.stack(rows)),
            )
        assert self._prepared_snapshot is not None
        index, prepared = self._prepared_snapshot
        indices = [index.get(path, len(index)) for path in paths]
        if not indices:
            return prepared._view(0, 0)
        if indices == list(range(indices[0], indices[0] + len(indices))):
            return prepared._view(indices[0], indices[0] + len(indices))
        return prepared.take(indices)

    def paired_similarity(self, notes_a: Sequence[Note], notes_b: Sequence[Note]) -> np.ndarray:
        """Score corresponding pairs without a Cartesian matrix."""
        scores = self._prepared_paths([n.path for n in notes_a]).paired(
            self._prepared_paths([n.path for n in notes_b])
        )
        np.clip(scores, 0.0, 1.0, out=scores)
        return scores

    def mean_similarity(self, notes: Sequence[Note], others: Sequence[Note] | None = None) -> float:
        """Stream the nonnegative mean, within notes or between populations."""
        prepared = self._prepared_paths([n.path for n in notes])
        peer = None if others is None else self._prepared_paths([n.path for n in others])
        return prepared.mean_similarity(peer)

    def mean_similarity_matches(
        self,
        notes: Sequence[Note],
        threshold: float,
        others: Sequence[Note] | None = None,
        *,
        inclusive: bool = True,
    ) -> bool:
        """Certify a mean threshold; only ambiguous decisions use canonical sums."""
        prepared = self._prepared_paths([n.path for n in notes])
        peer = None if others is None else self._prepared_paths([n.path for n in others])
        return prepared.mean_compare(threshold, peer, inclusive=inclusive)

    def similar_pairs(
        self, notes: Sequence[Note], threshold: float, *, inclusive: bool = True
    ) -> Iterator[tuple[Note, Note]]:
        """Stream threshold matches in input row order without a dense matrix."""
        threshold = _threshold(threshold)
        prepared = self._prepared_paths([n.path for n in notes])
        # Vault similarities project signed cosines onto [0,1]. A nonpositive
        # threshold therefore also includes negative raw cosines as appropriate.
        if threshold < 0 or (threshold == 0 and inclusive):
            yield from ((a, b) for i, a in enumerate(notes) for b in notes[i + 1 :])
            return
        for i, j in prepared.matching_pairs(threshold, inclusive=inclusive):
            yield notes[i], notes[j]

    def _embedding_or_zeros(self, path: str) -> np.ndarray:
        try:
            return self._backend.get_embedding(path)
        except KeyError:
            return np.zeros(SEMANTIC_DIM)

    def _overlay_cached_similarities(
        self, result: np.ndarray, paths_a: list[str], paths_b: list[str]
    ) -> None:
        """Replace computed values with any already in the similarity cache.

        Walks whichever is smaller, the cache or the pair grid, so the cost
        is O(min(cache size, pairs)) rather than one key build per pair.
        """
        cache = self._similarity_cache
        if not cache:
            return
        if len(cache) >= len(paths_a) * len(paths_b):
            for i, a in enumerate(paths_a):
                for j, b in enumerate(paths_b):
                    cached = cache.get((a, b) if a <= b else (b, a))
                    if cached is not None:
                        result[i, j] = cached
            return

        rows: dict[str, list[int]] = {}
        for i, path in enumerate(paths_a):
            rows.setdefault(path, []).append(i)
        cols: dict[str, list[int]] = {}
        for j, path in enumerate(paths_b):
            cols.setdefault(path, []).append(j)
        for (low, high), value in cache.items():
            for row_path, col_path in ((low, high), (high, low)):
                row_idx = rows.get(row_path)
                col_idx = cols.get(col_path)
                if row_idx is not None and col_idx is not None:
                    result[np.ix_(row_idx, col_idx)] = value
                if low == high:
                    break

    # Graph operations

    def _ensure_link_graph(self) -> None:
        """Resolve each edge once, sharing the result in both graph directions."""
        if self._link_graph is not None:
            return
        # Only user notes are sources or targets: journal suggestions link to
        # the notes they mention, and counting those as backlinks would turn
        # every suggested note into a hub. link_index() holds user notes only,
        # so a link to a journal note simply does not resolve here.
        notes = self.notes()
        ids = {note.path: i for i, note in enumerate(notes)}
        index = self.link_index()
        outgoing: list[list[int]] = [[] for _ in notes]
        for source, note in enumerate(notes):
            # One edge per target. A link back to the note itself ("[[#Section]]",
            # "[[Own title]]") is navigation within the note, not a connection:
            # counted, it made the note its own backlink and therefore a "hub".
            seen: set[str] = {note.path}
            for link in note.links:
                if not self.source_eligibility.references_allowed(
                    self._all_notes_link_index(), [link.target], note.path
                ):
                    continue
                path = index.resolve(link.target, note.path)
                if path is not None and path not in seen:
                    seen.add(path)
                    outgoing[source].append(ids[path])
        self._link_graph = NoteGraph.build(notes, outgoing)

    def resolved_graph(self) -> NoteGraph:
        """The canonical eligible graph; resolve strings only at its boundary."""
        self._ensure_link_graph()
        assert self._link_graph is not None
        return self._link_graph

    def backlinks(self, note: Note) -> list[Note]:
        """Find notes that link to this note through the canonical session graph.

        Link resolution happens once while building the flat graph; callers
        receive a list in the original source-note order.

        Args:
            note: Target note

        Returns:
            List of notes with links to target
        """
        graph = self.resolved_graph()
        row = graph.ids.get(note.path)
        if row is None:
            return []
        start, stop = graph.incoming_offsets[row], graph.incoming_offsets[row + 1]
        if start == stop:
            return []
        return [graph.notes[i] for i in graph.incoming[start:stop]]

    def outgoing_links(self, note: Note) -> list[Note]:
        """Find notes that this note links to through the canonical session graph.

        Symmetric counterpart to backlinks(). Returns resolved Note objects
        for all outgoing links from this note.

        The flat graph resolves each edge once and retains link traversal order.

        Args:
            note: Source note

        Returns:
            List of notes that this note links to
        """
        graph = self.resolved_graph()
        row = graph.ids.get(note.path)
        if row is None:
            return []
        start, stop = graph.outgoing_offsets[row], graph.outgoing_offsets[row + 1]
        if start == stop:
            return []
        return [graph.notes[i] for i in graph.outgoing[start:stop]]

    def orphans(self, count: int | None = None) -> list[Note]:
        """Find notes with no outgoing or incoming links.

        Builds the linked-note sets once, then set-checks each note: O(N + M).
        (The previous LEFT-JOIN formulation was O(N x M) - its OR-join on
        l2.target is not sargable, so SQLite scanned the full links index for
        every note, and the composite index added for it went unused.)

        Args:
            count: Maximum number to return. If None, return all.

        Returns:
            List of orphan notes, most recently modified first
        """
        graph = self.resolved_graph()
        full_index = self._all_notes_link_index()

        def has_outgoing(note: Note) -> bool:
            # Known references share the graph's eligibility boundary. Truly
            # unresolved links still count as outgoing, as they always have;
            # links to session output or back to this note do not.
            for link in note.links:
                known = full_index.matching_paths(link.target) or full_index.candidates(
                    link.target, note.path
                )
                if known and not self.source_eligibility.references_allowed(
                    full_index, [link.target], note.path
                ):
                    continue
                target = full_index.resolve(link.target, note.path)
                if (
                    target != note.path
                    and not is_geist_journal_path(target or "", self._journal_prefixes)
                    and (target is None or self._idea_source_allowed(target))
                ):
                    return True
            return False

        result = [
            note
            for note in sorted(self.notes(), key=lambda n: (-n.modified.timestamp(), n.path))
            if not has_outgoing(note)
            and graph.incoming_offsets[graph.ids[note.path]]
            == graph.incoming_offsets[graph.ids[note.path] + 1]
        ]
        return result if count is None else result[:count]

    def hubs(self, count: int = 10) -> list[Note]:
        """Find most-linked-to notes using the canonical resolved link graph.

        Args:
            count: Number of hubs to return

        Returns:
            Notes with at least one backlink, sorted by backlink count
            descending
        """
        graph = self.resolved_graph()
        ranked = [
            (graph.incoming_offsets[i + 1] - graph.incoming_offsets[i], note)
            for i, note in enumerate(graph.notes)
            if graph.incoming_offsets[i + 1] != graph.incoming_offsets[i]
        ]
        ranked.sort(key=lambda pair: (-pair[0], pair[1].path))
        return [note for _, note in ranked[:count]]

    def notes_grouped_by_creation_date(
        self, min_per_day: int = 1, exclude_journal: bool = True
    ) -> dict[str, list[Note]]:
        """Group notes by creation date.

        Provides temporal aggregation without exposing SQL implementation.
        Use this instead of direct database queries for grouping notes by date.

        Args:
            min_per_day: Minimum notes per day to include in results
            exclude_journal: If True, exclude "geist journal/" notes (default)

        Returns:
            Dictionary mapping date strings (YYYY-MM-DD) to lists of notes
            created on that date. Days sort by decreasing count then date.
            Notes within a day sort by their full vault-relative paths.
        """
        cursor = self.db.execute(
            """
            SELECT DATE(created) as creation_date,
                   GROUP_CONCAT(path, char(31)) as note_paths
            FROM notes
            GROUP BY DATE(created)
            HAVING COUNT(*) >= ?
            ORDER BY COUNT(*) DESC
            """,
            (min_per_day,),
        )

        result: dict[str, list[Note]] = {}
        for row in cursor.fetchall():
            date_str, paths_str = row
            if paths_str:
                # GROUP_CONCAT has no guaranteed input order. A fresh index
                # can observe a different directory order on the same vault.
                paths = sorted(
                    p
                    for p in paths_str.split("\x1f")
                    if not exclude_journal or not is_geist_journal_path(p, self._journal_prefixes)
                )
                # Batch load notes for efficiency
                notes_map = self.vault.get_notes_batch(paths)
                # Preserve order and filter out None
                notes: list[Note] = []
                for p in paths:
                    note = notes_map.get(p)
                    if note is not None and self._idea_source_allowed(note.path):
                        notes.append(note)
                if len(notes) >= min_per_day:
                    result[date_str] = notes

        return dict(sorted(result.items(), key=lambda item: (-len(item[1]), item[0])))

    def session_count(self) -> int:
        """Get the number of sessions recorded for this vault.

        Returns:
            Number of sessions
        """
        cursor = self.db.execute(
            "SELECT COUNT(*) FROM sessions WHERE date <= ?",
            (self.session.date.strftime("%Y-%m-%d"),),
        )
        result = cursor.fetchone()
        return result[0] if result else 0

    def session_dates_for_note(self, note: Note) -> list[str]:
        """Get session dates when a note had embeddings computed.

        Args:
            note: Note to look up

        Returns:
            List of date strings (YYYY-MM-DD) in ascending order
        """
        cursor = self.db.execute(
            """
            SELECT s.date
            FROM session_embeddings se
            JOIN sessions s ON se.session_id = s.session_id
            WHERE se.note_path = ? AND s.date <= ?
            ORDER BY s.date ASC
            """,
            (note.path, self.session.date.strftime("%Y-%m-%d")),
        )
        dates: list[str] = []
        for row in cursor.fetchall():
            val = row[0]
            if hasattr(val, "strftime"):
                dates.append(val.strftime("%Y-%m-%d"))
            else:
                dates.append(str(val))
        return dates

    def session_embeddings_by_session(
        self,
    ) -> list[tuple[int, str, list[np.ndarray]]]:
        """Get embeddings grouped by session for temporal analysis.

        Geist journal notes are excluded: each session writes one after it
        runs, so counting them would make later sessions look different
        simply because more session output exists.

        Returns:
            List of (session_id, date_str, embeddings) tuples
            ordered by date DESC, limited to 5 most recent sessions.
        """
        cursor = self.db.execute(
            """
            SELECT session_id, date FROM sessions
            WHERE date <= ?
            ORDER BY date DESC
            LIMIT 5
            """,
            (self.session.date.strftime("%Y-%m-%d"),),
        )
        sessions = cursor.fetchall()

        result_list: list[tuple[int, str, list[np.ndarray]]] = []
        for session_id, session_date in sessions:
            emb_cursor = self.db.execute(
                """
                SELECT note_path, embedding FROM session_embeddings
                WHERE session_id = ?
                """,
                (session_id,),
            )
            embeddings = [
                decode_meaning_vector(embedding)
                for path, embedding in emb_cursor.fetchall()
                if not is_geist_journal_path(path, self._journal_prefixes)
                and self._idea_source_allowed(path)
            ]
            date_str = datetime.fromisoformat(str(session_date)).strftime("%Y-%m-%d")
            result_list.append((session_id, date_str, embeddings))

        return result_list

    def _cluster_history_identity(self) -> list[int | str]:
        """Version historical labels by the canonical clustering configuration."""
        config = self.vault.config.clustering
        return [
            2,
            config.min_cluster_size,
            config.labeling_method,
            config.n_label_terms,
            *sorted(set(self.source_eligibility.exclude_paths)),
            *self._journal_prefixes[1:],
        ]

    def persist_cluster_labels(self, assignments: dict[str, str]) -> None:
        """Record this session's cluster assignment for each note.

        Stores the label on the note's session_embeddings row so future
        sessions can compare assignments over time (the data that
        previous_cluster_label_for_note() reads; written for the retired
        cluster_evolution_tracker). This replaces the complete canonical assignment snapshot;
        omitted notes (noise/unclustered) become NULL. Labels carry their
        configuration identity so incompatible historical runs are not compared.

        Args:
            assignments: Mapping of note path -> cluster label for the
                current session
        """
        with owned_transaction(self.db, "VaultContext.persist_cluster_labels"):
            self.db.execute(
                "UPDATE session_embeddings SET cluster_label = NULL WHERE session_id = ?",
                (self.session.session_id,),
            )
            self.db.executemany(
                """
                UPDATE session_embeddings SET cluster_label = ?
                WHERE session_id = ? AND note_path = ?
                """,
                [
                    (
                        json.dumps(
                            {"configuration": self._cluster_history_identity(), "label": label}
                        ),
                        self.session.session_id,
                        path,
                    )
                    for path, label in assignments.items()
                ],
            )

    def previous_cluster_label_for_note(self, note: Note, session_id: int) -> str | None:
        """Get the cluster label for a note in a previous session.

        Args:
            note: Note to look up
            session_id: The session ID to check

        Returns:
            Cluster label string or None if not found
        """
        row = self.db.execute(
            """
            SELECT se.cluster_label
            FROM session_embeddings se
            JOIN sessions s ON s.session_id = se.session_id
            WHERE se.session_id = ? AND se.note_path = ? AND s.date <= ?
            """,
            (session_id, note.path, self.session.date.strftime("%Y-%m-%d")),
        ).fetchone()
        if not row or not row[0]:
            return None
        try:
            record = json.loads(row[0])
        except (ValueError, TypeError):
            return None  # Legacy labels have no trustworthy algorithm identity.
        if (
            not isinstance(record, dict)
            or record.get("configuration") != self._cluster_history_identity()
        ):
            return None
        label = record.get("label")
        return label if isinstance(label, str) else None

    def recent_session_ids(self, count: int = 3) -> list[int]:
        """Get the most recent session IDs.

        Args:
            count: Maximum number of session IDs to return

        Returns:
            List of session IDs ordered by date descending
        """
        cursor = self.db.execute(
            """
            SELECT session_id FROM sessions
            WHERE date <= ?
            ORDER BY date DESC
            LIMIT ?
            """,
            (self.session.date.strftime("%Y-%m-%d"), count),
        )
        return [row[0] for row in cursor.fetchall()]

    def warm_clusters(self, timeout_seconds: int = CLUSTERING_TIMEOUT_SECONDS) -> bool:
        """Compute this session's canonical clusters once, under their own budget.

        Clustering a large vault can take longer than one geist's timeout, and a
        geist timeout discarded the half-built result, so cluster geists failed
        every session. Calling this before geists run keeps clustering out of
        their budgets; on timeout the session proceeds with no clusters.

        Returns:
            True if clusters are ready (possibly empty), False on timeout.
        """
        from .execution_timeout import GeistTimeoutError, alarm_timeout

        try:
            with alarm_timeout(timeout_seconds):
                self.get_clusters()
            return True
        except GeistTimeoutError:
            config = self.vault.config.clustering
            key = (config.min_cluster_size, config.labeling_method, config.n_label_terms)
            self._clusters_cache[key] = {}
            logger.warning(
                "Clustering exceeded %ds; cluster geists see no clusters this session",
                timeout_seconds,
            )
            return False

    def get_clusters(self, min_size: int | None = None) -> dict[int, Cluster]:
        """Get cluster assignments and labels for current session.

        Uses HDBSCAN clustering on the session's meaning vectors, then labels
        each cluster with the configured method (``clustering.labeling_method``:
        KeyBERT by default, or c-TF-IDF with MMR diversity filtering).

        Results are cached by size and labeling settings. Only the configured
        cluster size writes canonical history; alternate sizes are exploratory.

        Args:
            min_size: Minimum notes required to form a cluster; defaults to config

        Returns:
            Dictionary mapping cluster_id to a Cluster with fields
            ``cluster_id``, ``label`` ("keyword, list, here"),
            ``formatted_label``, ``notes`` (list[Note]), ``size`` and
            ``centroid`` (np.ndarray)
        """
        config = self.vault.config.clustering
        min_size = config.min_cluster_size if min_size is None else min_size
        cache_key = (min_size, config.labeling_method, config.n_label_terms)
        canonical = min_size == config.min_cluster_size
        if cache_key in self._clusters_cache:
            cached = self._clusters_cache[cache_key]
            if canonical and self._persisted_cluster_key != cache_key:
                self.persist_cluster_labels(
                    {
                        note.path: cluster.label
                        for cluster in cached.values()
                        for note in cluster.notes
                    }
                )
                self._persisted_cluster_key = cache_key
            return cached

        # Import optional dependency
        try:
            from sklearn.cluster import HDBSCAN  # type: ignore[import-untyped]
        except ImportError:
            logger.warning("sklearn not available, clustering disabled")
            empty_result: dict[int, Cluster] = {}
            self._clusters_cache[cache_key] = empty_result
            return empty_result

        from . import cluster_labeling

        # Use cached session embeddings instead of re-querying DB
        embeddings_dict = self._user_embeddings

        if len(embeddings_dict) < min_size * 2:  # Need at least 2 clusters worth
            empty_result_2: dict[int, Cluster] = {}
            if canonical:
                self.persist_cluster_labels({})
                self._persisted_cluster_key = cache_key
            self._clusters_cache[cache_key] = empty_result_2
            return empty_result_2

        paths = sorted(embeddings_dict)
        embeddings_array = np.array([embeddings_dict[p] for p in paths])

        # Run HDBSCAN clustering
        clusterer = HDBSCAN(min_cluster_size=min_size, min_samples=3)
        # Brute-force distances are ~8x faster than the default kd-tree in 384
        # dimensions but hold an N x N matrix (~0.4 GB at 5k notes). Ties in
        # mutual-reachability distance can reassign a handful of points
        # (measured <= 0.1%), an accepted difference; above the limit the
        # memory-bounded default is kept.
        if len(paths) <= BRUTE_HDBSCAN_MAX_NOTES:
            clusterer.set_params(algorithm="brute")
        labels = clusterer.fit_predict(embeddings_array)

        # Group notes by cluster
        clusters: dict[int, list[Note]] = {}
        cluster_paths: dict[int, list[str]] = {}

        for i, label in enumerate(labels):
            if label == -1:  # Noise points
                continue
            if label not in clusters:
                clusters[label] = []
                cluster_paths[label] = []

            note = self.get_note(paths[i])
            if note:
                clusters[label].append(note)
                cluster_paths[label].append(paths[i])

        if not clusters:
            empty_result_3: dict[int, Cluster] = {}
            if canonical:
                self.persist_cluster_labels({})
                self._persisted_cluster_key = cache_key
            self._clusters_cache[cache_key] = empty_result_3
            return empty_result_3

        # Generate labels using cluster_labeling module (single source of truth)
        labeling_method = self.vault.config.clustering.labeling_method
        n_terms = self.vault.config.clustering.n_label_terms

        if labeling_method == "keybert":
            cluster_labels_raw = cluster_labeling.label_keybert(
                paths,
                labels,
                self.db,
                n_terms=n_terms,
                computer=getattr(self.session, "computer", None),
                note_vectors=self._user_embeddings,
            )
        else:  # Default to tfidf
            cluster_labels_raw = cluster_labeling.label_tfidf(
                paths, labels, self.db, n_terms=n_terms
            )

        # Build result with formatted labels and centroids
        result: dict[int, Cluster] = {}

        for cluster_id, notes in clusters.items():
            # Get embeddings for this cluster
            cluster_embeddings_arr = np.array(
                [embeddings_dict[path] for path in cluster_paths[cluster_id]]
            )

            # Calculate centroid (mean of embeddings)
            centroid = np.mean(cluster_embeddings_arr, axis=0)

            # Format label as phrase
            keyword_label = cluster_labels_raw.get(cluster_id, f"Cluster {cluster_id}")
            formatted_label = format_cluster_label(keyword_label)

            result[cluster_id] = Cluster(
                cluster_id=cluster_id,
                label=keyword_label,
                formatted_label=formatted_label,
                notes=notes,
                size=len(notes),
                centroid=centroid,
            )

        # Persist this session's assignments so future sessions can compare
        # cluster membership over time (formerly cluster_evolution_tracker).
        if canonical:
            self.persist_cluster_labels(
                {
                    path: result[cluster_id].label
                    for cluster_id in result
                    for path in cluster_paths[cluster_id]
                }
            )
            self._persisted_cluster_key = cache_key

        # Cache result for this session
        self._clusters_cache[cache_key] = result

        return result

    def get_cluster_representatives(
        self,
        cluster_id: int,
        count: int = 3,
        clusters: dict[int, Cluster] | None = None,
    ) -> list[Note]:
        """Get most representative notes for a cluster.

        Finds notes closest to the cluster centroid, which are the most
        "typical" or "central" notes in the cluster.

        Args:
            cluster_id: Cluster ID from get_clusters()
            count: Number of representative notes to return
            clusters: Optional pre-computed clusters dict from get_clusters().
                     If not provided, will call get_clusters() internally.
                     Passing this avoids redundant clustering.

        Returns:
            Up to count notes closest to cluster centroid
        """
        if clusters is None:
            clusters = self.get_clusters()

        if cluster_id not in clusters:
            return []

        cluster = clusters[cluster_id]
        centroid = cluster.centroid
        notes = cluster.notes

        valid = [note for note in notes if note.path in self._user_embeddings]
        if not valid:
            return []
        prepared = self._prepared_paths([note.path for note in valid])
        return [valid[i] for i, _score in prepared.nearest(UnitRows(centroid[None, :]), count)[0]]

    def unlinked_pairs(
        self, count: int = 10, candidate_limit: int = 200
    ) -> list[tuple[Note, Note]]:
        """Find semantically similar note pairs with no links between them.

        Streams threshold matches with canonical pair scores, discards linked
        pairs and retains only the requested top results. Linked threshold
        matches also incur scoring; no full score matrix is retained.

        Args:
            count: Number of pairs to return
            candidate_limit: Maximum number of notes to consider (to avoid O(n²) on large vaults)

        Returns:
            List of (note_a, note_b) tuples with similarity above 0.5,
            sorted by similarity descending
        """
        all_notes = self.notes()

        # Optimise for large vaults by limiting candidate set
        if len(all_notes) > candidate_limit:
            # Sample a diverse set: recent notes + random notes
            recent = self.recent_notes(count=candidate_limit // 2)
            # Use set for O(1) membership check instead of O(N) list membership
            recent_set = set(recent)
            remaining = [n for n in all_notes if n not in recent_set]
            random_notes = self.sample(remaining, min(candidate_limit // 2, len(remaining)))
            notes = recent + random_notes
        else:
            notes = all_notes

        valid_notes = [note for note in notes if note.path in self._embeddings]
        prepared = self._prepared_paths([note.path for note in valid_notes])
        graph = self.resolved_graph()
        graph_ids = [graph.ids[note.path] for note in valid_notes]
        candidates = (
            (valid_notes[i], valid_notes[j], score)
            for i, j, score in prepared.scored_matching_pairs(0.5, inclusive=False)
            if not graph.connected(graph_ids[i], graph_ids[j])
        )
        # nlargest is stable for equal keys, preserving input pair order while
        # retaining only the requested result count rather than every match.
        return [(a, b) for a, b, _score in heapq.nlargest(count, candidates, key=lambda x: x[2])]

    def links_between(self, a: Note, b: Note) -> list[Link]:
        """Find all links between two notes (bidirectional).

        Args:
            a: First note
            b: Second note

        Returns:
            List of links between the notes
        """

        if not self._idea_source_allowed(a.path) or not self._idea_source_allowed(b.path):
            return []
        index = self.link_index()
        full_index = self._all_notes_link_index()
        links_ab = [
            link
            for link in a.links
            if self.source_eligibility.references_allowed(full_index, [link.target], a.path)
            and index.resolve(link.target, a.path) == b.path
        ]
        links_ba = [
            link
            for link in b.links
            if self.source_eligibility.references_allowed(full_index, [link.target], b.path)
            and index.resolve(link.target, b.path) == a.path
        ]

        return links_ab + links_ba

    def has_link(self, a: Note, b: Note) -> bool:
        """Check if there's a direct link between two notes (bidirectional).

        Returns True if a links to b OR b links to a.

        Args:
            a: First note
            b: Second note

        Returns:
            True if notes are linked, False otherwise
        """
        if a.path == b.path:
            return bool(self.links_between(a, b))
        graph = self.resolved_graph()
        left, right = graph.ids.get(a.path), graph.ids.get(b.path)
        if (
            left is None
            or right is None
            or a.links != graph.notes[left].links
            or b.links != graph.notes[right].links
        ):
            # Ad-hoc Note values can describe links outside the synced snapshot.
            return bool(self.links_between(a, b))
        return graph.connected(left, right)

    def graph_neighbours(self, note: Note) -> list[Note]:
        """Get all notes connected to this note by links (cached, bidirectional).

        Returns notes that:
        - This note links to (outgoing links)
        - Link to this note (incoming links / backlinks)

        Uses session-scoped caching for performance. Now that backlinks() and
        outgoing_links() are cached, this method benefits from their caching
        and adds its own layer to avoid recomputing the union.

        Args:
            note: Query note

        Returns:
            List of connected notes (no duplicates)
        """
        # Check cache first
        if note.path in self._graph_neighbours_cache:
            return self._graph_neighbours_cache[note.path]

        # Outgoing targets then backlink sources, deduplicated in first-seen
        # order. (A set would order Notes by string hash, which changes per
        # process and broke same-seed replay for geists that sample this list.)
        result = list(dict.fromkeys([*self.outgoing_links(note), *self.backlinks(note)]))

        # Cache the result
        self._graph_neighbours_cache[note.path] = result
        return result

    # Temporal queries

    def old_notes(self, count: int = 10) -> list[Note]:
        """Find least recently modified notes.

        Args:
            count: Number of notes to return

        Returns:
            List of old notes, sorted by modification time ascending
        """
        return sorted(self.notes(), key=lambda note: (note.modified.timestamp(), note.path))[:count]

    def recent_notes(self, count: int = 10) -> list[Note]:
        """Find most recently modified notes.

        Args:
            count: Number of notes to return

        Returns:
            List of recent notes, sorted by modification time descending
        """
        ordered = sorted(self.notes(), key=lambda note: (-note.modified.timestamp(), note.path))
        return ordered[:count]

    # Reflective lens analysis

    def surprisal_scores(self, k_neighbours: int = 10) -> dict[str, float]:
        """Surprisal = 1 - cosine(note, centroid of its k nearest neighbours).

        How unexpected is each note given its own semantic neighbourhood?
        Values lie in [0, 2] (cosine ∈ [-1, 1]); in practice [0, 1].

        Computed for ALL notes in one vectorised pass and session-cached,
        so every geist and vault function shares the result.

        Algorithm (O(N²·d) flops, but as blocked BLAS matmuls, NOT a
        Python loop):

        1. E = row-normalised embedding matrix (paths in sorted order)
        2. For each 1024-row block B: S_B = E[B] @ E.T
        3. Top-k neighbour indices per row via np.argpartition
        4. centroid_i = normalise(mean(E[topk_i]));
           surprisal_i = 1 - E[i] · centroid_i, clipped to [0.0, 2.0]

        Args:
            k_neighbours: Number of nearest neighbours forming the centroid

        Returns:
            Mapping of note path to surprisal score; empty dict when the
            vault has fewer than k_neighbours + 1 embedded notes (surprisal
            is meaningless in a near-empty vault)
        """
        if k_neighbours in self._surprisal_cache:
            return self._surprisal_cache[k_neighbours]

        if k_neighbours < 1 or len(self._user_embeddings) < k_neighbours + 1:
            scores: dict[str, float] = {}
        else:
            paths, prepared = self._current_directions()
            scores = _surprisal_from_topk(paths, prepared, self._current_topk(k_neighbours))
        self._surprisal_cache[k_neighbours] = scores
        return scores

    def _current_directions(self) -> tuple[list[str], UnitRows]:
        """Retain prepared metadata even when excluding interspersed journals."""
        if self._current_prepared is None:
            paths = sorted(self._user_embeddings)
            self._current_prepared = (paths, self._prepared_paths(paths))
        return self._current_prepared

    def _current_topk(self, k: int) -> np.ndarray:
        """This session's top-k neighbour indices (1 <= k < N), computed once.

        surprisal_scores() and neighbour_churn() both need it; before it was
        shared, every session ran the O(N^2) pass twice.
        """
        if k not in self._current_topk_cache:
            _paths, prepared = self._current_directions()
            self._current_topk_cache[k] = _prepared_topk(prepared, k)
        return self._current_topk_cache[k]

    def neighbour_churn(self, since_days: int = 180, k: int = 10) -> dict[str, ChurnResult]:
        """Jaccard churn between each note's current semantic neighbours and
        its neighbours as of the nearest session at or before
        (session date - since_days).

        Graceful degradation:

        - No session that old → falls back to the OLDEST available session,
          but only if it is at least 30 days older than the current session;
          otherwise returns {} (geists then return []).
        - The historical session is never the current session itself.
        - Only notes embedded in BOTH epochs receive a ChurnResult.

        Implementation:

        1. ONE bulk SELECT loads the historical session's embeddings —
           never per-note queries
        2. Two blocked top-k passes, one per epoch; the current epoch's
           index is session-cached and shared with surprisal_scores()
        3. Set-based Jaccard per note (O(k) each):
           churn = 1 - |old ∩ new| / |old ∪ new| (0.0 if both empty)

        Session-cached per (since_days, k).

        Args:
            since_days: How far back to look for the historical session
            k: Number of neighbours per note in each epoch

        Returns:
            Mapping of note path to ChurnResult for notes present in both
            epochs; empty dict when no suitable historical session exists
        """
        cache_key = (since_days, k)
        if cache_key in self._churn_cache:
            return self._churn_cache[cache_key]

        result = self._compute_neighbour_churn(since_days, k)
        self._churn_cache[cache_key] = result
        return result

    def _compute_neighbour_churn(self, since_days: int, k: int) -> dict[str, ChurnResult]:
        """Compute neighbour churn against a historical session (uncached).

        Args:
            since_days: How far back to look for the historical session
            k: Number of neighbours per note in each epoch

        Returns:
            Mapping of note path to ChurnResult (see neighbour_churn)
        """
        current_date = self.session.date
        cutoff = (current_date - timedelta(days=since_days)).strftime("%Y-%m-%d")

        row = self.db.execute(
            """
            SELECT session_id, date FROM sessions
            WHERE date <= ?
            ORDER BY date DESC
            LIMIT 1
            """,
            (cutoff,),
        ).fetchone()

        if row is None:
            # Fallback: oldest session, but only if >= 30 days older than
            # the current session date
            row = self.db.execute(
                "SELECT session_id, date FROM sessions ORDER BY date ASC LIMIT 1"
            ).fetchone()
            if row is None:
                return {}
            min_age_cutoff = (current_date - timedelta(days=30)).strftime("%Y-%m-%d")
            if str(row[1]) > min_age_cutoff:
                return {}

        historical_session_id = int(row[0])
        # Never compare the current session against itself
        if historical_session_id == self.session.session_id:
            return {}

        # ONE bulk SELECT of the historical session's embeddings
        cursor = self.db.execute(
            """
            SELECT note_path, embedding FROM session_embeddings
            WHERE session_id = ?
            """,
            (historical_session_id,),
        )
        historical: dict[str, np.ndarray] = {}
        for note_path, embedding_bytes in cursor.fetchall():
            if not is_geist_journal_path(
                note_path, self._journal_prefixes
            ) and self._idea_source_allowed(note_path):
                historical[note_path] = decode_meaning_vector(embedding_bytes)

        if not historical or not self._user_embeddings:
            return {}

        # Top-k neighbour path sets per epoch (same blocked helper)
        old_paths = sorted(historical)
        old_matrix = np.stack([historical[p] for p in old_paths])
        old_sets = _topk_neighbour_sets(old_matrix, old_paths, k)

        # The current epoch's index is shared with surprisal_scores()
        new_paths, _prepared = self._current_directions()
        k_eff = min(k, len(new_paths) - 1)
        if k_eff <= 0:
            new_sets: dict[str, set[str]] = {path: set() for path in new_paths}
        else:
            new_sets = _neighbour_sets_from_indices(new_paths, self._current_topk(k_eff))

        # Jaccard churn for notes present in BOTH epochs
        result: dict[str, ChurnResult] = {}
        for path in sorted(old_sets.keys() & new_sets.keys()):
            old_neighbours = old_sets[path]
            new_neighbours = new_sets[path]
            result[path] = ChurnResult(
                churn=_jaccard_churn(old_neighbours, new_neighbours),
                departed=sorted(old_neighbours - new_neighbours),
                arrived=sorted(new_neighbours - old_neighbours),
            )

        return result

    # Metadata access

    def word_count(self, note: Note) -> int:
        """Count body words without computing unrelated linguistic metadata.

        Existing metadata and user inference providers retain their precedence.
        Providers can override word_count, so their full inference path is kept.
        The built-in-only path needs no metadata or voice analysis cache.
        """
        loader = self._metadata_loader
        # The CLI also supplies a loader for an empty inference directory.
        # Only the concrete empty loader is known to do no inference; custom
        # providers/subclasses may override infer_all without populating modules.
        has_inference = loader is not None and not (
            type(loader) is MetadataLoader and not loader.modules
        )
        if note.path in self._metadata_cache or has_inference:
            return int(self.metadata(note).get("word_count", 0))
        return len(note.body.split())

    def metadata(self, note: Note) -> dict[str, Any]:
        """Retrieve all inferred metadata for a note.

        Args:
            note: Note to get metadata for

        Returns:
            Dictionary of metadata properties
        """
        if note.path in self._metadata_cache:
            self._metadata_cache[note.path].update(self._derived_topic_metadata(note.path))
            return self._metadata_cache[note.path]

        # Built-in metadata. "Now" is the session date, not wall-clock, so
        # --date replays stay deterministic (same date + vault = same output).
        session_now = self.session.date
        # Count the note body: YAML frontmatter (tags, aliases, dates) is not
        # writing, and counting it made metadata-only notes look substantial.
        words = note.body.split()
        word_count = len(words)
        days_since_modified = max(0, (session_now.date() - note.modified.date()).days)
        task_count = len(_TASK_PATTERN.findall(note.content))
        completed_task_count = len(_COMPLETED_TASK_PATTERN.findall(note.content))
        unique_word_count = len({w.lower() for w in words})
        metadata = {
            "word_count": word_count,
            "link_count": len(note.links),
            # Outgoing links per word, as defined in the spec
            # (len(note.links) / max(1, word_count)); x100 = links per 100 words.
            "link_density": round(len(note.links) / max(1, word_count), 6),
            "tag_count": len(note.tags),
            "age_days": max(0, (session_now.date() - note.created.date()).days),
            "days_since_modified": days_since_modified,
            # 0 (fresh) -> 1 (stale); asymptotic: 30d=0.5, 90d=0.75, 365d~0.92.
            # Same curve as examples/metadata_inference/temporal.py, which can
            # still override these keys via enabled_modules.
            "staleness": round(1 - (1 / (1 + days_since_modified / 30)), 3),
            "has_tasks": task_count > 0,
            "task_count": task_count,
            "completed_task_count": completed_task_count,
            # Raw type-token ratio in [0, 1]. Length-biased: it falls as a
            # note grows, so any short stub scores ~1.0.
            "lexical_diversity": (round(unique_word_count / word_count, 3) if word_count else 0.0),
            # Root TTR (Guiraud's index): unique / sqrt(total). It cannot
            # exceed sqrt(word_count), so stubs score low, but it rises with
            # length on real prose - compare notes of broadly similar length.
            "root_ttr": (round(unique_word_count / word_count**0.5, 3) if word_count else 0.0),
            "reading_time": round(word_count / 200.0, 2),  # minutes at ~200 wpm
        }

        # Merge in linguistic voice metadata, from the same session cache as
        # voice(), so voice analysis runs once per note per session. Built-in
        # keys take precedence: both layers compute a lexical_diversity, and
        # metadata()["lexical_diversity"] is documented as the built-in raw TTR.
        for key, value in asdict(self.voice(note)).items():
            metadata.setdefault(key, value)

        # Run metadata inference modules if available
        if self._metadata_loader is not None:
            try:
                inferred, failed_modules = self._metadata_loader.infer_all(note, self)
                metadata.update(inferred)

                # Track failed modules for this note
                if failed_modules:
                    self.metadata_errors[note.path] = failed_modules
            except Exception as e:
                # Log error but don't fail - metadata inference is optional
                logger.error(
                    f"Error inferring metadata for {note.path}: {e}",
                    exc_info=True,
                    extra={"note_path": note.path},
                )

        metadata.update(self._derived_topic_metadata(note.path))
        self._metadata_cache[note.path] = metadata
        return metadata

    def voice(self, note: Note) -> VoiceMetadata:
        """Get typed linguistic voice properties for a note.

        Returns a VoiceMetadata dataclass with typed fields for temporal
        orientation, pronoun patterns, hedging, and structural features.
        Session-cached for performance.

        Use this instead of metadata()["temporal_orientation"] etc. for
        type-safe access with IDE autocompletion and mypy checking.

        Args:
            note: Note to analyse

        Returns:
            VoiceMetadata dataclass with all voice properties
        """
        if note.path in self._voice_cache:
            return self._voice_cache[note.path]

        voice = compute_voice(note.content)
        self._voice_cache[note.path] = voice
        return voice

    # Deterministic sampling

    def sample(self, items: Sequence[T], count: int) -> list[T]:
        """Deterministically sample count items.

        Args:
            items: List to sample from
            count: Number of items to sample

        Returns:
            Sample of count items (or fewer if list is smaller), in random order.
            Asking for all items still shuffles them: returning the input
            order made geists that sample and then take the first few name the
            same notes, in vault order, every session.
        """
        return self.rng.sample(items, min(max(count, 0), len(items)))

    def random_notes(self, count: int = 1) -> list[Note]:
        """Sample count random notes (session journal notes excluded).

        Args:
            count: Number of notes to sample

        Returns:
            Random sample of notes
        """
        notes = self.notes()
        return self.sample(notes, count)

    # Function registry

    def register_function(self, name: str, func: Callable[..., Any]) -> None:
        """Register a vault function.

        Args:
            name: Function name
            func: Callable function
        """
        if self._function_registry is not None:
            self._function_registry.register(name, func)
        else:
            self._functions[name] = func

    def call_function(self, name: str, *args: Any, **kwargs: Any) -> Any:
        """Call registered vault function.

        Args:
            name: Function name
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Function result

        Raises:
            KeyError: If function not found
            FunctionRegistryError: If a registry function raises
        """
        # Try function registry first
        if self._function_registry is not None:
            if self._function_registry.has_function(name):
                return self._function_registry.call(name, self, *args, **kwargs)

        # Fall back to local functions dict
        if name not in self._functions:
            raise KeyError(f"Function '{name}' not registered")

        return self._functions[name](self, *args, **kwargs)

    def list_functions(self) -> list[str]:
        """List all registered function names.

        Includes functions from the attached FunctionRegistry (builtins and
        user vault functions) as well as locally registered ones. Previously
        only the local dict was consulted, so this returned [] whenever a
        registry was attached - i.e. always, in production.

        Returns:
            Sorted list of function names
        """
        names = set(self._functions.keys())
        if self._function_registry is not None:
            names.update(self._function_registry.functions.keys())
        return sorted(names)

    def get_metadata_error_summary(self) -> dict[str, int]:
        """Get summary of metadata inference errors.

        Returns:
            Dictionary mapping module names to count of notes where they failed
        """
        module_error_counts: dict[str, int] = {}
        for note_path, failed_modules in self.metadata_errors.items():
            for module_name in failed_modules:
                module_error_counts[module_name] = module_error_counts.get(module_name, 0) + 1
        return module_error_counts
