"""Process-boundary recovery tests for journal/database reconciliation."""

import sqlite3
import subprocess
import sys
import textwrap
from datetime import datetime
from pathlib import Path

import pytest

from geistfabrik import Vault
from geistfabrik.journal_writer import JournalWriter
from geistfabrik.models import Suggestion


def _suggestion(text: str) -> Suggestion:
    return Suggestion(text=text, notes=[], geist_id="process-test")


def _crash_overwrite(vault_path: Path, db_path: Path) -> None:
    """Exit a second writer after replacing the journal but before SQLite commits."""
    child_code = textwrap.dedent(
        """
        import os
        import sys
        from datetime import datetime
        from pathlib import Path

        from geistfabrik import Vault
        from geistfabrik.journal_writer import JournalWriter
        from geistfabrik.models import Suggestion

        vault_path = Path(sys.argv[1])
        db_path = Path(sys.argv[2])
        vault = Vault(vault_path, db_path)
        real_install = JournalWriter._install_staged_file

        def install_then_exit(self, temporary_path, session_path, **kwargs):
            real_install(self, temporary_path, session_path, **kwargs)
            os._exit(73)

        JournalWriter._install_staged_file = install_then_exit
        JournalWriter(vault_path, vault.db).write_session(
            datetime(2025, 1, 2),
            [Suggestion(text="new", notes=[], geist_id="process-test")],
            overwrite=True,
        )
        """
    )
    child = subprocess.run(
        [sys.executable, "-c", child_code, str(vault_path), str(db_path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert child.returncode == 73, child.stderr


def test_journal_recovers_after_process_exits_between_file_replace_and_commit(
    tmp_path: Path,
) -> None:
    """A fresh process reconciles a replaced file with the rolled-back database."""
    vault_path = tmp_path / "vault"
    vault_path.mkdir()
    db_path = tmp_path / "vault.db"
    date = datetime(2025, 1, 2)

    setup = Vault(vault_path, db_path)
    session_path = JournalWriter(vault_path, setup.db).write_session(date, [_suggestion("old")])
    old_bytes = session_path.read_bytes()
    setup.close()

    _crash_overwrite(vault_path, db_path)
    assert b"new" in session_path.read_bytes()
    assert list((vault_path / "geist journal").glob(".*.pending"))

    observer = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        assert observer.execute("SELECT suggestion_text FROM session_suggestions").fetchall() == [
            ("old",)
        ]
    finally:
        observer.close()

    recovered = Vault(vault_path, db_path)
    try:
        JournalWriter(vault_path, recovered.db)
        assert session_path.read_bytes() == old_bytes
        assert recovered.db.execute(
            "SELECT suggestion_text FROM session_suggestions"
        ).fetchall() == [("old",)]
        assert not list((vault_path / "geist journal").glob(".*.pending"))
    finally:
        recovered.close()


@pytest.mark.parametrize("outcome", ["commit", "rollback", "automatic_rollback"])
def test_finished_writer_cannot_remove_later_crash_record(tmp_path: Path, outcome: str) -> None:
    """Run B in the gap after A releases the lock but before A can clean up."""
    vault_path = tmp_path / "vault"
    vault_path.mkdir()
    db_path = tmp_path / "vault.db"
    date = datetime(2025, 1, 2)
    setup = Vault(vault_path, db_path)
    try:
        session = JournalWriter(vault_path, setup.db).write_session(date, [_suggestion("original")])
    finally:
        setup.close()

    class InterleavedConnection(sqlite3.Connection):
        crashed = False

        def run_second_writer(self) -> None:
            assert not self.in_transaction
            self.crashed = True
            _crash_overwrite(vault_path, db_path)
            assert b"new" in session.read_bytes()

        def commit(self) -> None:
            if self.crashed:
                super().commit()
            elif outcome == "commit":
                super().commit()
                self.run_second_writer()
            else:
                if outcome == "automatic_rollback":
                    self.rollback()
                raise sqlite3.OperationalError("injected commit failure")

        def rollback(self) -> None:
            super().rollback()
            if not self.crashed:
                self.run_second_writer()

    first = sqlite3.connect(db_path, factory=InterleavedConnection)
    try:
        writer = JournalWriter(vault_path, first)
        if outcome == "commit":
            writer.write_session(date, [_suggestion("first")], overwrite=True)
        else:
            with pytest.raises(sqlite3.OperationalError, match="injected commit failure"):
                writer.write_session(date, [_suggestion("first")], overwrite=True)
        assert first.crashed
        assert not first.in_transaction
    finally:
        first.close()

    # Only a fresh recovery may consume B's files. A has no authority over them.
    pending, backup = writer._pending_paths(session)
    assert pending.exists() and backup.exists()
    assert b"new" in session.read_bytes()
    expected = "first" if outcome == "commit" else "original"
    recovered = Vault(vault_path, db_path)
    try:
        JournalWriter(vault_path, recovered.db)
        assert expected in session.read_text()
        assert recovered.db.execute(
            "SELECT suggestion_text FROM session_suggestions"
        ).fetchall() == [(expected,)]
        assert not pending.exists() and not backup.exists()
    finally:
        recovered.close()


def test_committed_cleanup_defers_if_another_writer_owns_database(tmp_path: Path) -> None:
    """A busy cleanup must neither delete without the lock nor undo a committed write."""
    vault_path = tmp_path / "vault"
    vault_path.mkdir()
    db_path = tmp_path / "vault.db"
    Vault(vault_path, db_path).close()
    other = sqlite3.connect(db_path, timeout=0)

    class ContendedConnection(sqlite3.Connection):
        def commit(self) -> None:
            super().commit()
            other.execute("BEGIN IMMEDIATE")

    first = sqlite3.connect(db_path, timeout=0, factory=ContendedConnection)
    try:
        writer = JournalWriter(vault_path, first)
        session = writer.write_session(datetime(2025, 1, 2), [_suggestion("committed")])
        pending, _ = writer._pending_paths(session)
        assert not first.in_transaction
        assert pending.exists()
        initial = session.read_bytes()
        other.rollback()
        JournalWriter(vault_path, first)
        assert not pending.exists()
        assert initial == session.read_bytes()
        assert first.execute("SELECT suggestion_text FROM session_suggestions").fetchall() == [
            ("committed",)
        ]
    finally:
        other.close()
        first.close()
