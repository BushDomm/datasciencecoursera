import pytest


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    """Point the app at an empty temp SQLite DB for the duration of a test."""
    from app import db
    from app.config import config

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    if getattr(db._local, "conn", None):
        db._local.conn.close()
        db._local.conn = None
    yield
    if getattr(db._local, "conn", None):
        db._local.conn.close()
        db._local.conn = None
