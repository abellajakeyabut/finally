from pathlib import Path

from app.main import find_static_dir


def test_static_dir_env_wins(tmp_path: Path, monkeypatch):
    (tmp_path / "index.html").write_text("<html></html>")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    assert find_static_dir() == tmp_path


def test_static_dir_ignores_dirs_without_index(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))     # exists but empty
    found = find_static_dir()
    assert found != tmp_path
    assert found is None or (found / "index.html").is_file()
