"""Unit tests for tools/binary_discovery.py (no FreeCAD or slicer install needed)."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import binary_discovery as bd  # noqa: E402


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return str(path)


@pytest.fixture
def no_path_hits():
    with patch("binary_discovery.shutil.which", return_value=None) as which:
        yield which


@pytest.fixture
def nothing_exists():
    with patch("binary_discovery.os.path.exists", return_value=False):
        yield


class TestFreecadcmd:
    def test_env_override_wins_over_search_list(self, tmp_path, no_path_hits):
        override = _touch(tmp_path / "custom" / "freecadcmd")
        with patch("binary_discovery.os.path.exists", side_effect=lambda p: True):
            assert bd.find_freecadcmd(env={"FREECAD_CMD": override}) == override

    def test_missing_env_override_falls_back_to_search(self, tmp_path, no_path_hits):
        default = bd.FREECADCMD_PATHS[1]
        with patch("binary_discovery.os.path.exists", side_effect=lambda p: p == default):
            assert bd.find_freecadcmd(env={"FREECAD_CMD": str(tmp_path / "nope")}) == default

    def test_search_order_is_preserved(self, no_path_hits):
        paths = bd.freecadcmd_search_paths(env={})
        assert paths[: len(bd.FREECADCMD_PATHS)] == bd.FREECADCMD_PATHS
        assert paths[0] == "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"

    def test_first_existing_path_wins(self, no_path_hits):
        existing = set(bd.FREECADCMD_PATHS[2:])
        with patch("binary_discovery.os.path.exists", side_effect=lambda p: p in existing):
            assert bd.find_freecadcmd(env={}) == bd.FREECADCMD_PATHS[2]

    def test_path_fallback_appended_last(self, tmp_path):
        on_path = _touch(tmp_path / "bin" / "freecadcmd")
        with (
            patch("binary_discovery.shutil.which", return_value=on_path),
            patch("binary_discovery.os.path.exists", side_effect=lambda p: p == on_path),
        ):
            assert bd.freecadcmd_search_paths(env={})[-1] == on_path
            assert bd.find_freecadcmd(env={}) == on_path

    def test_nothing_found_returns_none(self, no_path_hits, nothing_exists):
        assert bd.find_freecadcmd(env={}) is None

    def test_explicit_search_paths(self, tmp_path):
        found = _touch(tmp_path / "b")
        assert bd.find_freecadcmd(search_paths=[str(tmp_path / "a"), found]) == found

    def test_windows_paths_only_on_nt(self, tmp_path, no_path_hits):
        env = {"PROGRAMFILES": str(tmp_path / "pf")}
        exe = _touch(tmp_path / "pf" / "FreeCAD 1.0" / "bin" / "freecadcmd.exe")
        assert exe not in bd.freecadcmd_search_paths(env=env)
        with patch.object(bd.os, "name", "nt"):
            paths = bd.freecadcmd_search_paths(env=env)
        assert exe in paths

    def test_windows_newest_version_first(self, tmp_path, no_path_hits):
        env = {"PROGRAMFILES": str(tmp_path / "pf"), "LOCALAPPDATA": str(tmp_path / "local")}
        old = _touch(tmp_path / "pf" / "FreeCAD 0.21" / "bin" / "freecadcmd.exe")
        new = _touch(tmp_path / "pf" / "FreeCAD 1.0" / "bin" / "freecadcmd.exe")
        user = _touch(tmp_path / "local" / "Programs" / "FreeCAD 1.1" / "bin" / "freecadcmd.exe")
        with patch.object(bd.os, "name", "nt"):
            paths = bd.freecadcmd_search_paths(env=env)
            found = bd.find_freecadcmd(env=env)
        assert paths.index(new) < paths.index(old)
        assert user in paths
        assert found == new


class TestFreecadGui:
    def test_env_override_wins(self, tmp_path, no_path_hits):
        override = _touch(tmp_path / "FreeCAD")
        with patch("binary_discovery.os.path.exists", side_effect=lambda p: True):
            assert bd.find_freecad_gui_binary(env={"FREECAD_GUI_BINARY": override}) == override

    def test_missing_env_override_falls_back(self, tmp_path):
        default = bd.FREECAD_GUI_PATHS[3]
        with patch("binary_discovery.os.path.exists", side_effect=lambda p: p == default):
            assert bd.find_freecad_gui_binary(env={"FREECAD_GUI_BINARY": str(tmp_path / "x")}) == default

    def test_search_order_is_preserved(self):
        assert bd.freecad_gui_search_paths(env={}) == bd.FREECAD_GUI_PATHS
        assert bd.FREECAD_GUI_PATHS[0] == "/Applications/FreeCAD.app/Contents/MacOS/FreeCAD"
        assert bd.FREECAD_GUI_PATHS[-1] == "/snap/freecad/current/bin/freecad"

    def test_nothing_found_returns_none(self, nothing_exists):
        assert bd.find_freecad_gui_binary(env={}) is None

    def test_windows_paths_only_on_nt(self, tmp_path):
        env = {"PROGRAMFILES": str(tmp_path)}
        exe = _touch(tmp_path / "FreeCAD 1.0" / "bin" / "FreeCAD.exe")
        assert exe not in bd.freecad_gui_search_paths(env=env)
        with patch.object(bd.os, "name", "nt"):
            assert bd.find_freecad_gui_binary(env=env) == exe


class TestSlicer:
    def test_override_wins(self):
        with patch("binary_discovery.shutil.which", return_value="/usr/bin/prusa-slicer"):
            assert bd.find_slicer_binary("prusa", binary_override="/my/slicer") == "/my/slicer"

    def test_prusa_order_path_names_before_app_bundles(self):
        paths = bd.slicer_search_paths("prusa", env={})
        assert paths[:2] == ["prusa-slicer", "PrusaSlicer"]
        assert paths[2] == "/Applications/Original Prusa Drivers/PrusaSlicer.app/Contents/MacOS/PrusaSlicer"

    def test_orca_order(self):
        paths = bd.slicer_search_paths("orca", env={})
        assert paths == ["orca-slicer", "OrcaSlicer", "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer"]

    def test_which_hit(self):
        with patch("binary_discovery.shutil.which", return_value="/usr/local/bin/orca-slicer"):
            assert bd.find_slicer_binary("orca", env={}) == "/usr/local/bin/orca-slicer"

    def test_absolute_candidate_when_not_on_path(self, no_path_hits):
        target = "/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer"
        with patch("binary_discovery.os.path.exists", side_effect=lambda p: p == target):
            assert bd.find_slicer_binary("prusa", env={}) == target

    def test_nothing_found_returns_none(self, no_path_hits, nothing_exists):
        assert bd.find_slicer_binary("prusa", env={}) is None
        assert bd.find_slicer_binary("orca", env={}) is None

    @pytest.mark.parametrize(
        ("engine", "rel"),
        [
            ("prusa", ("Prusa3D", "PrusaSlicer", "prusa-slicer-console.exe")),
            ("orca", ("OrcaSlicer", "orca-slicer.exe")),
        ],
    )
    def test_windows_paths_only_on_nt(self, tmp_path, no_path_hits, engine, rel):
        env = {"PROGRAMFILES": str(tmp_path)}
        exe = _touch(tmp_path.joinpath(*rel))
        assert exe not in bd.slicer_search_paths(engine, env=env)
        with (
            patch.object(bd.os, "name", "nt"),
            patch("binary_discovery.os.path.exists", side_effect=lambda p: p == exe),
        ):
            assert bd.find_slicer_binary(engine, env=env) == exe


def test_default_env_is_os_environ(tmp_path, monkeypatch):
    exe = _touch(tmp_path / "freecadcmd")
    monkeypatch.setenv("FREECAD_CMD", exe)
    assert bd.find_freecadcmd() == exe
