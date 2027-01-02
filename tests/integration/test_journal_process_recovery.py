"""Process-boundary recovery tests for journal/database reconciliation."""

import hashlib
import json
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


def _crash_overwrite(
    vault_path: Path, db_path: Path, *, empty: bool = False, after_commit: bool = False
) -> None:
    """Kill a writer after replacement, on either side of SQLite's commit."""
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

        if sys.argv[3] == "committed":
            JournalWriter._cleanup_committed = lambda *args: os._exit(73)
        else:
            JournalWriter._install_staged_file = install_then_exit
        rows = [] if sys.argv[4] == "empty" else [
            Suggestion(text="new", notes=[], geist_id="process-test")
        ]
        JournalWriter(vault_path, vault.db).write_session(
            datetime(2025, 1, 2),
            rows,
            overwrite=True,
        )
        """
    )
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            child_code,
            str(vault_path),
            str(db_path),
            "committed" if after_commit else "uncommitted",
            "empty" if empty else "nonempty",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert child.returncode == 73, child.stderr


@pytest.mark.parametrize("empty", [True, False])
@pytest.mark.parametrize("after_commit", [False, True])
def test_same_rows_do_not_hide_commit_boundary(
    tmp_path: Path, empty: bool, after_commit: bool
) -> None:
    """Only a committed overwrite may consume the prior hand-edited journal."""
    vault_path = tmp_path / "vault"
    vault_path.mkdir()
    db_path = tmp_path / "vault.db"
    setup = Vault(vault_path, db_path)
    try:
        writer = JournalWriter(vault_path, setup.db)
        rows = [] if empty else [_suggestion("new")]
        session = writer.write_session(datetime(2025, 1, 2), rows)
        generated = session.read_bytes()
        edited = generated + b"\nHandwritten annotation.\n"
        session.write_bytes(edited)
        pending, backup = writer._pending_paths(session)
    finally:
        setup.close()

    _crash_overwrite(vault_path, db_path, empty=empty, after_commit=after_commit)
    assert session.read_bytes() == generated
    assert pending.exists() and backup.read_bytes() == edited
    recovered = Vault(vault_path, db_path)
    try:
        JournalWriter(vault_path, recovered.db)
        assert session.read_bytes() == (generated if after_commit else edited)
        assert not pending.exists() and not backup.exists()
    finally:
        recovered.close()


def test_recovery_of_identical_bytes_can_resume_after_restore(tmp_path: Path) -> None:
    """A crash after backup restoration leaves only the original and pending files."""
    vault_path = tmp_path / "vault"
    vault_path.mkdir()
    vault = Vault(vault_path)
    try:
        writer = JournalWriter(vault_path, vault.db)
        date = datetime(2025, 1, 2)
        session = writer.write_session(date, [])
        original = session.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        pending, backup = writer._write_pending_record(
            session,
            had_old_file=True,
            expected_database_hash=writer._expected_state_hash(date, []),
            expected_file_hash=digest,
            old_file_hash=digest,
            generation="a" * 32,
        )
        assert not backup.exists()
        JournalWriter(vault_path, vault.db)
        assert session.read_bytes() == original
        assert not pending.exists()
    finally:
        vault.close()


@pytest.mark.parametrize("generation", [None, "g" * 32, 1])
def test_invalid_generation_preserves_recovery_files(tmp_path: Path, generation: object) -> None:
    vault_path = tmp_path / "vault"
    vault_path.mkdir()
    vault = Vault(vault_path)
    try:
        writer = JournalWriter(vault_path, vault.db)
        session = writer.write_session(datetime(2025, 1, 2), [])
        pending, backup = writer._pending_paths(session)
        backup.write_bytes(b"old")
        pending.write_text(
            json.dumps(
                {
                    "version": 2,
                    "session": session.name,
                    "generation": generation,
                    "had_old_file": True,
                    "expected_database_hash": "a" * 64,
                    "expected_file_hash": "b" * 64,
                    "old_file_hash": "c" * 64,
                }
            )
        )
        with pytest.raises(RuntimeError, match="Invalid journal recovery record"):
            JournalWriter(vault_path, vault.db)
        assert pending.exists() and backup.read_bytes() == b"old"
        assert not vault.db.in_transaction
    finally:
        vault.close()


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
