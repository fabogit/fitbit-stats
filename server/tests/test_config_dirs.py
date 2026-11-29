"""Where the app keeps its files: the packaged server and the desktop shell must agree."""
import platform
import sys
from pathlib import Path

import pytest

import config


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """Pretends to be the PyInstaller build, with a home folder and no shell-provided folder."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.delenv("CLIENT_PUBLIC_DIR", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    return tmp_path


def test_frozen_server_uses_the_folder_the_shell_passes(frozen, monkeypatch):
    shell_folder = frozen / "xdg" / "com.fitstats"
    monkeypatch.setenv("CLIENT_PUBLIC_DIR", str(shell_folder))
    assert config.initial_output_dir() == str(shell_folder)
    assert shell_folder.is_dir()                       # created when missing
    assert not (frozen / "home").exists()              # nothing is written to the fallback folder


def test_an_empty_value_from_the_shell_counts_as_none(frozen, monkeypatch):
    monkeypatch.setenv("CLIENT_PUBLIC_DIR", "")
    assert config.initial_output_dir() == config.frozen_data_dir()


@pytest.mark.parametrize("system, expected", [
    ("Linux", ("home", ".local", "share", "com.fitstats")),
    ("Darwin", ("home", "Library", "Application Support", "com.fitstats")),
])
def test_frozen_server_started_by_hand_keeps_the_folder_of_earlier_versions(
        frozen, monkeypatch, system, expected):
    monkeypatch.setattr(platform, "system", lambda: system)
    folder = config.initial_output_dir()
    assert folder == str(frozen.joinpath(*expected))
    assert (frozen / "home").is_dir() and folder.endswith("com.fitstats")


def test_frozen_server_started_by_hand_on_windows_uses_appdata(frozen, monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setenv("APPDATA", str(frozen / "roaming"))
    assert config.initial_output_dir() == str(frozen / "roaming" / "com.fitstats")


@pytest.fixture
def from_sources(monkeypatch, tmp_path):
    """Pretends to run from sources, with the default folder moved into a temporary one."""
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv("CLIENT_PUBLIC_DIR", raising=False)
    monkeypatch.setattr(config, "SOURCE_OUTPUT_DIR", tmp_path / "sources" / "output")
    return tmp_path


def test_the_default_of_a_server_run_from_sources_is_next_to_config_py():
    assert config.SOURCE_OUTPUT_DIR == Path(config.__file__).parent / "output"
    assert config.SOURCE_OUTPUT_DIR.is_absolute()


def test_the_default_does_not_depend_on_the_folder_the_server_is_launched_from(
        from_sources, monkeypatch):
    here, there = from_sources / "here", from_sources / "there"
    here.mkdir()
    there.mkdir()
    monkeypatch.chdir(here)
    first = config.initial_output_dir()
    monkeypatch.chdir(there)
    second = config.initial_output_dir()
    assert first == second == str(from_sources / "sources" / "output")
    assert Path(first).is_absolute() and Path(first).is_dir()      # created when missing
    assert sorted(p.name for p in from_sources.iterdir()) == ["here", "sources", "there"]


def test_the_default_is_the_real_folder_next_to_config_py_when_nothing_is_patched(
        monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv("CLIENT_PUBLIC_DIR", raising=False)
    assert config.initial_output_dir() == str(Path(config.__file__).parent / "output")


def test_a_folder_named_from_sources_is_used_as_it_is_and_not_created(from_sources, monkeypatch):
    monkeypatch.setenv("CLIENT_PUBLIC_DIR", str(from_sources / "out"))
    assert config.initial_output_dir() == str(from_sources / "out")
    assert not (from_sources / "out").exists()         # not created here: the pipeline does it
    assert not (from_sources / "sources").exists()     # and the default is left alone


def test_an_empty_value_counts_as_none_from_sources(from_sources, monkeypatch):
    monkeypatch.setenv("CLIENT_PUBLIC_DIR", "")
    assert config.initial_output_dir() == str(from_sources / "sources" / "output")
