"""Filesystem identity keeps session output out of every idea index."""

import json
from pathlib import Path

import pytest

from geistfabrik import lexical_index
from geistfabrik.journal_paths import JOURNAL_PREFIXES, geist_journal_prefixes
from geistfabrik.vault import Vault
from tests.fixtures.helpers import VaultBuilder


def mixed_case_journal(root: Path, spelling: str = "Geist Journal") -> Path:
    """Use native case-insensitivity, or a directory alias on case-sensitive CI.

    Scanning returns the stored capitalized path while the writer's lowercase
    path reaches the same directory, just as on default macOS APFS volumes.
    """
    stored = root / spelling
    stored.mkdir()
    writer_path = root / "geist journal"
    if not writer_path.exists():
        writer_path.symlink_to(stored.name, target_is_directory=True)
    return stored


@pytest.mark.parametrize("spelling", ["Geist Journal", "GEIST JOURNAL"])
def test_mixed_case_journal_is_not_user_writing(tmp_path: Path, spelling: str) -> None:
    mixed_case_journal(tmp_path, spelling)
    builder = VaultBuilder(tmp_path)
    seed_path = builder.note("Seed", f"orchard cider apples [[Target]] [[{spelling}/Echo]]")
    builder.note("Twin", "orchard cider apples pruning")
    builder.note("Target", "glacier moraine crevasse")
    journal_path = builder.note("Echo", "orchard cider apples [[Seed]] [[Target]]", folder=spelling)
    ctx = builder.build()
    try:
        assert journal_path in {note.path for note in ctx.vault.all_notes()}
        assert {note.path for note in ctx.notes()} == {"Seed.md", "Twin.md", "Target.md"}
        assert journal_path in {note.path for note in ctx.journal_notes()}
        assert ctx.get_note(journal_path) is not None
        resolved = ctx.resolve_link_target(f"{spelling}/Echo", seed_path)
        assert resolved is not None and resolved.path == journal_path
        seed = ctx.get_note(seed_path)
        target = ctx.get_note("Target.md")
        assert seed is not None and target is not None
        assert {note.path for note in ctx.neighbours(seed, count=20)} == {"Twin.md", "Target.md"}
        assert ctx.backlinks(target) == [seed]
        assert ctx.outgoing_links(seed) == [target]
        assert set(ctx.get_all_embeddings()) == {"Seed.md", "Twin.md", "Target.md"}
        grouped = ctx.notes_grouped_by_creation_date(min_per_day=3)
        assert {note.path for notes in grouped.values() for note in notes} == {
            "Seed.md",
            "Twin.md",
            "Target.md",
        }
        assert ctx.notes_grouped_by_creation_date(min_per_day=4) == {}
        history = ctx.session_embeddings_by_session()
        assert len(history) == 1 and len(history[0][2]) == 3
        assert ctx._topic_index().state(journal_path).status == "excluded"
        assert ctx._topic_index().state(seed_path).status == "complete"
        counts = dict(ctx.db.execute("SELECT path, counts_json FROM lexical_notes"))
        assert json.loads(counts[journal_path]) == {}
        assert json.loads(counts[seed_path])
    finally:
        ctx.vault.close()


def test_distinct_case_sensitive_folder_remains_user_writing(tmp_path: Path) -> None:
    stored = tmp_path / "Geist Journal"
    stored.mkdir()
    writer_path = tmp_path / "geist journal"
    if writer_path.exists():
        pytest.skip("This filesystem cannot hold distinct case variants")
    writer_path.mkdir()
    builder = VaultBuilder(tmp_path)
    user_path = builder.note("Orchard", "orchard cider apples", folder=stored.name)
    nested = builder.note("Nested", "glacier moraine", folder="Archive/geist journal")
    similar = builder.note("geist journal ideas", "violin bow rosin")
    session_path = builder.journal("Echo", "engine generated suggestions")
    ctx = builder.build()
    try:
        assert geist_journal_prefixes(tmp_path) == JOURNAL_PREFIXES
        assert {note.path for note in ctx.notes()} == {user_path, nested, similar}
        assert {note.path for note in ctx.journal_notes()} == {session_path}
        assert ctx._topic_index().state(user_path).status == "complete"
        assert ctx._topic_index().state(session_path).status == "excluded"
        counts = dict(ctx.db.execute("SELECT path, counts_json FROM lexical_notes"))
        assert json.loads(counts[user_path])
        assert json.loads(counts[session_path]) == {}
    finally:
        ctx.vault.close()


def test_missing_journal_does_not_hide_capitalized_user_folder(tmp_path: Path) -> None:
    (tmp_path / "Geist Journal").mkdir()
    if (tmp_path / "geist journal").exists():
        pytest.skip("The capitalized directory is the journal on this filesystem")
    assert geist_journal_prefixes(tmp_path) == JOURNAL_PREFIXES


def test_upgrade_clears_unchanged_mixed_case_journal_lexical_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored = mixed_case_journal(tmp_path)
    (stored / "saved.md").write_text("orchard cider apples", encoding="utf-8")
    with monkeypatch.context() as old:
        old.setattr(lexical_index, "EXTRACTION_VERSION", 7)
        old.setattr("geistfabrik.vault.geist_journal_prefixes", lambda root: JOURNAL_PREFIXES)
        old.setattr(Vault, "lexical_options", lambda self: self.config.lexical_analysis)
        vault = Vault(tmp_path)
        vault.sync()
    try:
        before = vault.db.execute(
            "SELECT counts_json FROM lexical_notes WHERE path='Geist Journal/saved.md'"
        ).fetchone()
        assert before is not None and json.loads(before[0])
        assert vault.sync() == 0
        after = vault.db.execute(
            "SELECT counts_json FROM lexical_notes WHERE path='Geist Journal/saved.md'"
        ).fetchone()
        assert after is not None and json.loads(after[0]) == {}
        assert list(vault.db.execute("SELECT term FROM lexical_terms WHERE documents > 0")) == []
    finally:
        vault.close()
