import pytest

from app import db


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    """A fresh, initialised database in a temp dir."""
    path = tmp_path / "sub" / "finally.db"  # parent dir is created by the db layer
    monkeypatch.setenv("DB_PATH", str(path))
    db.init_db()
    return path
