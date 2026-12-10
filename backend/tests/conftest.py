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
    # Point the app's store at an isolated temp DB before the lifespan opens it.
    monkeypatch.setenv("POCKETMERE_DB", str(tmp_path / "api.db"))
    from fastapi.testclient import TestClient

    from pocketmere.app import app

    with TestClient(app) as c:
        yield c
