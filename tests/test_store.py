from datetime import datetime, timedelta, timezone
import json
import sqlite3

import pytest

from exp_tracker.storage.schema import STATEMENTS, VERSION
from exp_tracker.storage.store import Store


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def at(seconds):
    return START + timedelta(seconds=seconds)


@pytest.fixture
def store(tmp_path):
    with Store(tmp_path / "tracker.sqlite3") as db:
        db.add_channel("alice")
        char = db.add_character("alice", "Mage")
        db.select_character("alice", char, at=at(0))
        db.start_session("alice", at=at(0))
        yield db


@pytest.mark.parametrize('allow_migration',[True,False])
def test_fresh_store_initializes_schema11_without_bootstrapping_roster(tmp_path,allow_migration):
    from exp_tracker.storage.streamer_roster import ready
    path=tmp_path/'new.sqlite3'
    with Store(path,allow_migration=allow_migration) as store:
        assert store.schema_version==11 and not ready(store)
        store.add_channel('newchannel')
    with Store(path,allow_migration=False) as store:
        assert store.schema_version==11 and store._channel('newchannel')


def test_selected_character_invalidation_returns_to_pending_without_reselecting_on_restore(store):
    before=store.state('alice')
    cid=before['selected_character_id']
    store.invalidate_character('alice',cid,reason='Unrelated character')
    pending=store.state('alice')['selected_character_id']
    assert pending!=cid and store._pending_character(pending)
    assert store.state('alice')['session'] is None
    store.invalidate_character('alice',cid,reason='Reviewed ownership',restore=True)
    assert store.state('alice')['selected_character_id']==pending


def test_schema_version_foreign_keys_and_ownership(store):
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == VERSION
    assert store.db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert store.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    store.add_channel("bob")
    other = store.add_character("bob", "Warrior")
    with pytest.raises(ValueError, match="belong"):
        store.select_character("alice", other)
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("UPDATE streamers SET selected_character_id=? WHERE login='alice'", (other,))
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("INSERT INTO sessions(streamer_id,character_id,started_at) VALUES (1,?,'2026')", (other,))


@pytest.mark.parametrize("version", [0, VERSION + 1])
def test_refuse_unknown_or_unversioned_existing_database(tmp_path, version):
    path = tmp_path / "existing.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE existing(value)")
        db.execute(f"PRAGMA user_version={version}")
    with pytest.raises(ValueError):
        Store(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM existing").fetchone()[0] == 0


def test_no_implicit_character_or_session(tmp_path):
    with Store(tmp_path / "new.sqlite3") as db:
        db.add_channel("alice")
        db.add_character("alice", "Mage")
        with pytest.raises(ValueError, match="select"):
            db.start_session("alice", at=at(0))
        assert db.state("alice")["session"] is None and db.state("alice")["selected_character_id"] is None


def test_end_start_idempotency_and_control_ordering(store):
    session = store.start_session("alice", at=at(2))
    assert session == store.start_session("alice", at=at(3))
    with pytest.raises(ValueError):
        store.end_session("alice", at=at(-1))
    store.end_session("alice", at=at(10))
    store.end_session("alice", at=at(11))
    assert store.state("alice")["session"] is None
    with pytest.raises(ValueError):
        store.start_session("alice", at=at(5))


def test_version_one_migration_preserves_sessions(store, tmp_path):
    path = tmp_path / "version-one.sqlite3"
    with sqlite3.connect(path) as legacy:
        for statement in STATEMENTS:
            legacy.execute(statement)
        for table in ("streamers", "characters", "sessions"):
            columns = ",".join(row[1] for row in legacy.execute(f"PRAGMA table_info({table})"))
            rows = store.db.execute(f"SELECT {columns} FROM {table}").fetchall()
            marks = ",".join("?" for _ in rows[0])
            legacy.executemany(f"INSERT INTO {table}({columns}) VALUES ({marks})", rows)
        legacy.execute("PRAGMA user_version=1")
    with Store(path) as migrated:
        assert migrated.db.execute("PRAGMA user_version").fetchone()[0] == 10
        assert not migrated.db.execute("PRAGMA foreign_key_check").fetchall()
        assert migrated.state("alice") == store.state("alice")
