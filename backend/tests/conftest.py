from __future__ import annotations

import pytest

from pocketmere import store


@pytest.fixture()
def tmp_db(tmp_path):
    conn = store.connect(tmp_path / "test.db")
    store.init_db(conn)
    yield conn
    conn.close()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Isolate BOTH the DB and the project home before the app lifespan opens.
    # POCKETMERE_HOME also isolates the on-disk target cache (targets_cache_dir),
    # so these tests never read or write the developer's real ~/.pocketmere.
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    monkeypatch.setenv("POCKETMERE_DB", str(tmp_path / "api.db"))
    from fastapi.testclient import TestClient

    from pocketmere.app import app

    with TestClient(app) as c:
        yield c
