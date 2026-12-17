"""The version when running from source, and the built-in model under its default (server) name."""

import os

import pytest


def test_version_from_source_is_quiet(monkeypatch, caplog, tmp_path):
    import utils.utils as u
    monkeypatch.setattr(u, "get_file_path", lambda *names: str(tmp_path / "missing" / "__version__"))
    monkeypatch.setattr(u, "_source_version", None)
    with caplog.at_level("INFO"):
        version = u.get_application_version()
    assert version.endswith("(from source)") or version == "development version"
    assert not [r for r in caplog.records if r.levelname in ("ERROR", "CRITICAL")]


def test_version_file_wins(monkeypatch, tmp_path):
    import utils.utils as u
    (tmp_path / "__version__").write_text("v9.9.9\n")
    monkeypatch.setattr(u, "get_file_path", lambda *names: str(tmp_path / "__version__"))
    assert u.get_application_version() == "v9.9.9"


def test_default_model_name_is_the_built_in_model(tmp_path, monkeypatch):
    from UI.SettingsWindow import _same_local_model
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "gemma-2-2b-it-Q8_0.gguf").write_bytes(b"x")
    (tmp_path / "models" / "other.gguf").write_bytes(b"x")
    # The first Save in Settings must not reload the model
    assert _same_local_model("gemma2:2b-instruct-q8_0", "./models/gemma-2-2b-it-Q8_0.gguf")
    assert not _same_local_model("gemma2:2b-instruct-q8_0", "./models/other.gguf")
    assert not _same_local_model("./models/gemma-2-2b-it-Q8_0.gguf", "./models/other.gguf")


def test_load_or_unload_model_no_reload_for_the_same_file(tmp_path, monkeypatch):
    from UI.SettingsWindow import SettingsWindow
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "gemma-2-2b-it-Q8_0.gguf").write_bytes(b"x")
    unload, reload = SettingsWindow.load_or_unload_model(
        None, "gemma2:2b-instruct-q8_0", "./models/gemma-2-2b-it-Q8_0.gguf", True, True, "CPU", "CPU",
        4096, 4096, False, False)
    assert (unload, reload) == (False, False)
