import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.actions import ActionError, Actions, human_size, is_protected, resolve_path


def test_shutdown_preview_does_not_execute():
    result = Actions().shutdown(confirm=False)
    assert result.get("preview") is True


def test_restart_and_sleep_preview():
    actions = Actions()
    assert actions.restart(confirm=False).get("preview") is True
    assert actions.sleep(confirm=False).get("preview") is True


def test_delete_preview_never_deletes(tmp_path):
    target = tmp_path / "a.txt"
    target.write_text("hi", encoding="utf-8")
    result = Actions().delete(path=str(target), confirm=False)
    assert result.get("preview") is True
    assert target.exists()


def test_delete_refuses_home(monkeypatch):
    monkeypatch.setattr("app.actions.HOME", r"C:\Users\someone")
    assert is_protected(r"C:\Users\someone") is True
    assert is_protected(r"C:\Windows") is True
    assert is_protected(r"C:\Users\someone\Desktop") is False


def test_organize_preview_and_run(tmp_path):
    (tmp_path / "photo.jpg").write_bytes(b"x")
    (tmp_path / "doc.pdf").write_bytes(b"x")
    actions = Actions()
    preview = actions.organize(path=str(tmp_path), confirm=False)
    assert preview.get("preview") is True
    assert (tmp_path / "photo.jpg").exists()
    actions.organize(path=str(tmp_path), confirm=True)
    assert (tmp_path / "صور" / "photo.jpg").exists()
    assert (tmp_path / "مستندات" / "doc.pdf").exists()


def test_human_size():
    assert human_size(1024) == "1.0 KB"
    assert human_size(500) == "500 B"


def test_resolve_path_rejects_empty():
    with pytest.raises(ActionError):
        resolve_path("")
