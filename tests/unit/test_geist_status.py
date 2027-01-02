"""Tests for persistent per-geist failure tracking (geist_status, schema v8).

Before this, GeistMetadata.failure_count lived only in memory and the executor
was rebuilt every command, so the documented "disable after N failures" could
never trigger in real use. These tests pin the store semantics (consecutive
failures, reset on success, persistence) and the executor wiring (a geist
disabled in a prior session stays disabled in the next).
"""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import pytest

from geistfabrik.geist_executor import GeistExecutor, GeistTimeoutError
from geistfabrik.geist_status import GeistStatusStore
from geistfabrik.schema import SCHEMA_VERSION, get_schema_version, init_db, migrate_schema
from geistfabrik.vault_context import VaultContext


def _columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}


class TestSchemaV8:
    def test_fresh_schema_has_geist_status(self):
        db = init_db(None)
        assert "geist_status" in {
            r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert get_schema_version(db) == SCHEMA_VERSION
        assert _columns(db, "geist_status") == {
            "geist_id",
            "failure_count",
            "disabled",
            "last_error",
            "updated",
        }

    def test_migration_from_v7_adds_table(self):
        db = sqlite3.connect(":memory:")
        db.execute("PRAGMA user_version = 7")
        db.commit()
        migrate_schema(db)
        assert get_schema_version(db) == SCHEMA_VERSION
        # store works against the migrated DB
        GeistStatusStore(db).record_failure("g", "boom", max_failures=3)


class TestGeistStatusStore:
    @pytest.fixture
    def store(self):
        return GeistStatusStore(init_db(None))

    def test_failure_increments_until_disabled(self, store):
        s1 = store.record_failure("g", "err1", max_failures=3)
        assert (s1.failure_count, s1.disabled) == (1, False)
        s2 = store.record_failure("g", "err2", max_failures=3)
        assert (s2.failure_count, s2.disabled) == (2, False)
        s3 = store.record_failure("g", "err3", max_failures=3)
        assert (s3.failure_count, s3.disabled) == (3, True)
        assert store.load()["g"].disabled is True
        assert store.load()["g"].last_error == "err3"

    def test_failure_does_not_reenable_when_threshold_increases(self, store):
        first = store.record_failure("g", "e", max_failures=1)
        assert first.disabled is True
        second = store.record_failure("g", "still broken", max_failures=3)
        assert (second.failure_count, second.disabled) == (2, True)
        assert store.load()["g"].disabled is True

    def test_success_resets_consecutive_count(self, store):
        store.record_failure("g", "e", max_failures=3)
        store.record_failure("g", "e", max_failures=3)
        store.record_success("g")
        assert store.load()["g"].failure_count == 0
        assert store.load()["g"].disabled is False
        # After a reset it takes the full N failures again to disable.
        store.record_failure("g", "e", max_failures=3)
        assert store.load()["g"].disabled is False

    def test_reset_clears_row(self, store):
        store.record_failure("g", "e", max_failures=1)  # disabled immediately
        assert store.load()["g"].disabled is True
        store.reset("g")
        assert "g" not in store.load()

    def test_load_empty(self, store):
        assert store.load() == {}

    def test_persists_across_store_instances(self):
        db = init_db(None)
        GeistStatusStore(db).record_failure("g", "e", max_failures=2)
        GeistStatusStore(db).record_failure("g", "e", max_failures=2)
        # A brand-new store over the same DB sees the disabled state.
        assert GeistStatusStore(db).load()["g"].disabled is True

    def test_two_connections_increment_without_lost_update(self, tmp_path: Path):
        db_path = tmp_path / "status.db"
        init_db(db_path).close()
        first = sqlite3.connect(db_path, timeout=5, check_same_thread=False)
        second = sqlite3.connect(db_path, timeout=5, check_same_thread=False)
        barrier = threading.Barrier(2)
        counts: list[int] = []

        def fail(connection: sqlite3.Connection) -> None:
            barrier.wait()
            status = GeistStatusStore(connection).record_failure("g", "boom", max_failures=2)
            counts.append(status.failure_count)

        threads = [
            threading.Thread(target=fail, args=(first,)),
            threading.Thread(target=fail, args=(second,)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
        assert sorted(counts) == [1, 2]
        assert GeistStatusStore(first).load()["g"].disabled is True
        first.close()
        second.close()


# --- executor integration ---

GOOD_GEIST = "def suggest(vault):\n    return []\n"
BAD_GEIST = "def suggest(vault):\n    raise ValueError('boom')\n"


def _write_geist(directory: Path, name: str, body: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.py").write_text(body)


class _StubContext:
    """Minimal stand-in for VaultContext; test geists never read the context."""


def _stub_context() -> VaultContext:
    return cast(VaultContext, _StubContext())


class TestExecutorPersistence:
    def test_deadline_at_scope_exit_records_only_timeout(self, tmp_path, monkeypatch):
        """Deliver the deadline on the last step of a successful timed block."""
        store = GeistStatusStore(init_db(None))
        store.record_failure("race", "earlier failure", max_failures=3)
        _write_geist(tmp_path, "race", GOOD_GEIST)
        executor = GeistExecutor(tmp_path, max_failures=3, status_store=store)
        executor.load_geists()

        @contextmanager
        def expire_on_exit(seconds: int) -> Iterator[None]:
            yield
            raise GeistTimeoutError("deadline at scope exit")

        monkeypatch.setattr("geistfabrik.geist_executor._alarm_timeout", expire_on_exit)
        assert executor.execute_geist("race", _stub_context()) == []
        assert [entry["status"] for entry in executor.execution_log] == ["error"]
        assert executor.execution_log[0]["error_type"] == "timeout"
        assert [p.status for p in executor.execution_profiles] == ["timeout"]
        assert store.load()["race"].failure_count == 2
        assert executor.geists["race"].failure_count == 2

    def test_status_error_after_success_cannot_record_another_outcome(self, tmp_path, monkeypatch):
        """An uncertain status commit must propagate to the host."""
        store = GeistStatusStore(init_db(None))
        store.record_failure("race", "earlier failure", max_failures=3)
        _write_geist(tmp_path, "race", GOOD_GEIST)
        executor = GeistExecutor(tmp_path, max_failures=3, status_store=store)
        executor.load_geists()
        record_success = store.record_success

        def interrupted(geist_id: str) -> None:
            record_success(geist_id)
            raise sqlite3.OperationalError("interrupted after commit")

        monkeypatch.setattr(store, "record_success", interrupted)
        with pytest.raises(sqlite3.OperationalError, match="interrupted after commit"):
            executor.execute_geist("race", _stub_context())
        assert store.load()["race"].failure_count == 0
        assert executor.execution_log == []
        assert executor.execution_profiles == []

    def test_disabled_state_persists_into_a_new_executor(self, tmp_path):
        db = init_db(None)
        store = GeistStatusStore(db)
        geists_dir = tmp_path / "geists"
        _write_geist(geists_dir, "boom", BAD_GEIST)
        ctx = _stub_context()

        # Session 1: the geist fails three times across three "sessions"
        # (each a fresh executor over the SAME store), reaching the cap.
        for _ in range(3):
            ex = GeistExecutor(geists_dir, timeout=5, max_failures=3, status_store=store)
            ex.load_geists()
            ex.execute_geist("boom", ctx)

        # Next session: a fresh executor seeds is_enabled=False from the store
        # and skips the geist without executing it.
        ex = GeistExecutor(geists_dir, timeout=5, max_failures=3, status_store=store)
        ex.load_geists()
        assert ex.geists["boom"].is_enabled is False
        ex.execute_geist("boom", ctx)
        assert any(
            e.get("geist_id") == "boom" and e.get("status") == "skipped" for e in ex.execution_log
        )

    def test_success_reenables_after_failures(self, tmp_path):
        db = init_db(None)
        store = GeistStatusStore(db)
        geists_dir = tmp_path / "geists"

        # Two failures recorded out of band, then the geist is "fixed".
        store.record_failure("flip", "e", max_failures=3)
        store.record_failure("flip", "e", max_failures=3)
        _write_geist(geists_dir, "flip", GOOD_GEIST)

        ex = GeistExecutor(geists_dir, timeout=5, max_failures=3, status_store=store)
        ex.load_geists()
        assert ex.geists["flip"].failure_count == 2  # seeded from store
        ex.execute_geist("flip", _stub_context())

        # A successful run clears the persisted count without dropping the row.
        status = store.load()["flip"]
        assert (status.failure_count, status.disabled) == (0, False)
        assert ex.geists["flip"].failure_count == 0
        assert ex.execution_log[-1]["status"] == "success"

    def test_success_resets_failure_recorded_after_executor_loaded(self, tmp_path):
        db_path = tmp_path / "stale-success.db"
        init_db(db_path).close()
        executor_db = sqlite3.connect(db_path)
        concurrent_db = sqlite3.connect(db_path)
        geists_dir = tmp_path / "geists"
        _write_geist(geists_dir, "healthy", GOOD_GEIST)
        executor = GeistExecutor(
            geists_dir,
            status_store=GeistStatusStore(executor_db),
        )
        executor.load_geists()
        assert executor.geists["healthy"].failure_count == 0
        GeistStatusStore(concurrent_db).record_failure("healthy", "late", max_failures=3)

        executor.execute_geist("healthy", _stub_context())

        status = GeistStatusStore(executor_db).load()["healthy"]
        assert status.failure_count == 0
        assert status.disabled is False
        executor_db.close()
        concurrent_db.close()

    def test_explicit_forced_test_recovers_disabled_geist(self, tmp_path):
        db = init_db(None)
        store = GeistStatusStore(db)
        store.record_failure("fixed", "boom", max_failures=1)
        geists_dir = tmp_path / "geists"
        _write_geist(geists_dir, "fixed", GOOD_GEIST)

        executor = GeistExecutor(geists_dir, timeout=5, max_failures=1, status_store=store)
        executor.load_geists()
        assert executor.execute_geist("fixed", _stub_context()) == []
        assert executor.execution_log[-1]["status"] == "skipped"

        executor.execute_geist(
            "fixed",
            _stub_context(),
            allow_disabled=True,
        )
        assert executor.geists["fixed"].is_enabled is True
        assert store.load()["fixed"].failure_count == 0
        assert store.load()["fixed"].disabled is False

    def test_forced_broken_geist_remains_disabled(self, tmp_path):
        db = init_db(None)
        store = GeistStatusStore(db)
        store.record_failure("broken", "boom", max_failures=1)
        geists_dir = tmp_path / "geists"
        _write_geist(geists_dir, "broken", BAD_GEIST)
        executor = GeistExecutor(geists_dir, timeout=5, max_failures=1, status_store=store)
        executor.load_geists()
        executor.execute_geist(
            "broken",
            _stub_context(),
            allow_disabled=True,
        )
        assert store.load()["broken"].failure_count == 2
        assert store.load()["broken"].disabled is True
