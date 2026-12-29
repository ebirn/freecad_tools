#!/usr/bin/env python3
"""Unit tests for tools/export.py CLI passthrough."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import export as export_cli  # noqa: E402


class TestExportParseArgs:
    def test_parse_args_new_modes(self):
        with patch.object(sys, "argv", ["export.py", "--list-exports", "--gui-only", "--screenshots-only"]):
            args = export_cli.parse_args()

        assert args.list_exports is True
        assert args.gui_only is True
        assert args.screenshots_only is True

    def test_parse_args_gui_session_run(self):
        with patch.object(sys, "argv", ["export.py", "--gui-session", "run"]):
            args = export_cli.parse_args()

        assert args.gui_session == "run"

    def test_parse_args_slicer_dry_run(self):
        with patch.object(sys, "argv", ["export.py", "--slicer-dry-run"]):
            args = export_cli.parse_args()

        assert args.slicer_dry_run is True


class TestExportConfigDiscovery:
    def test_discover_config_file_prefers_unified_before_legacy(self, tmp_path):
        config_dir = tmp_path / ".freecad_tools"
        config_dir.mkdir()
        unified = config_dir / "config.yml"
        legacy_nested = config_dir / "export.yml"
        legacy_root = tmp_path / "export_config.yml"
        unified.write_text("export: []\n", encoding="utf-8")
        legacy_nested.write_text("export: []\n", encoding="utf-8")
        legacy_root.write_text("export: []\n", encoding="utf-8")

        assert export_cli.discover_config_file(tmp_path) == unified.resolve()

    def test_discover_config_file_supports_nested_legacy_export_yml(self, tmp_path):
        config_dir = tmp_path / ".freecad_tools"
        config_dir.mkdir()
        legacy_nested = config_dir / "export.yml"
        legacy_nested.write_text("export: []\n", encoding="utf-8")

        assert export_cli.discover_config_file(tmp_path) == legacy_nested.resolve()


class TestExportMainPassthrough:
    def test_main_passes_new_flags_to_fc_export(self):
        with (
            patch.object(
                sys,
                "argv",
                ["export.py", "--list-exports", "--gui-only", "--screenshots-only"],
            ),
            patch("export.subprocess.run") as mock_run,
            patch("export.Path.exists", return_value=True),
            patch("export.validate_config_schema", return_value=[]),
            patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            mock_run.return_value.returncode = 0

            with pytest.raises(SystemExit):
                export_cli.main()

        cmd = mock_run.call_args.args[0]
        assert "--list-exports" in cmd
        assert "--gui-only" in cmd
        assert "--screenshots-only" in cmd
        mock_exit.assert_called_once_with(0)

    def test_main_list_exports_with_name_passthrough(self):
        with (
            patch.object(sys, "argv", ["export.py", "--list-exports", "--name", "Demo"]),
            patch("export.subprocess.run") as mock_run,
            patch("export.Path.exists", return_value=True),
            patch("export.validate_config_schema", return_value=[]),
            patch("export.sys.exit", side_effect=SystemExit),
        ):
            mock_run.return_value.returncode = 0
            with pytest.raises(SystemExit):
                export_cli.main()

        cmd = mock_run.call_args.args[0]
        assert "--list-exports" in cmd
        assert "--name" in cmd
        assert "Demo" in cmd

    def test_dry_run_forwards_list_exports_and_gui_modes(self):
        with (
            patch.object(
                sys,
                "argv",
                ["export.py", "--dry-run", "--list-exports", "--gui-only", "--screenshots-only"],
            ),
            patch("export.subprocess.run") as mock_run,
            patch("export.Path.exists", return_value=True),
            patch("export.validate_config_schema", return_value=[]),
            patch("export.sys.exit", side_effect=SystemExit),
        ):
            mock_run.return_value.returncode = 0
            with pytest.raises(SystemExit):
                export_cli.main()

        cmd = mock_run.call_args.args[0]
        assert "--dry-run" in cmd
        assert "--list-exports" in cmd
        assert "--gui-only" in cmd
        assert "--screenshots-only" in cmd

    def test_dry_run_sets_environment_variable(self):
        with (
            patch.object(
                sys,
                "argv",
                ["export.py", "--dry-run"],
            ),
            patch("export.subprocess.run") as mock_run,
            patch("export.Path.exists", return_value=True),
            patch("export.validate_config_schema", return_value=[]),
            patch("export.sys.exit", side_effect=SystemExit),
        ):
            mock_run.return_value.returncode = 0
            with pytest.raises(SystemExit):
                export_cli.main()

        # Check that FREECAD_TOOLS_DRY_RUN was set in environment
        call_env = mock_run.call_args.kwargs.get("env", {})
        assert call_env.get("FREECAD_TOOLS_DRY_RUN") == "true"

    def test_dry_run_with_slicer_flags(self):
        with (
            patch.object(
                sys,
                "argv",
                ["export.py", "--dry-run", "--name", "slicer_test"],
            ),
            patch("export.subprocess.run") as mock_run,
            patch("export.Path.exists", return_value=True),
            patch("export.validate_config_schema", return_value=[]),
            patch("export.sys.exit", side_effect=SystemExit),
        ):
            mock_run.return_value.returncode = 0
            with pytest.raises(SystemExit):
                export_cli.main()

        cmd = mock_run.call_args.args[0]
        assert "--dry-run" in cmd
        assert "--name" in cmd
        assert "slicer_test" in cmd

    def test_main_passes_slicer_dry_run_to_fc_export(self):
        with (
            patch.object(sys, "argv", ["export.py", "--slicer-dry-run"]),
            patch("export.subprocess.run") as mock_run,
            patch("export.Path.exists", return_value=True),
            patch("export.validate_config_schema", return_value=[]),
            patch("export.sys.exit", side_effect=SystemExit),
        ):
            mock_run.return_value.returncode = 0
            with pytest.raises(SystemExit):
                export_cli.main()

        cmd = mock_run.call_args.args[0]
        assert "--slicer-dry-run" in cmd
        call_env = mock_run.call_args.kwargs.get("env", {})
        assert call_env.get("FREECAD_TOOLS_SLICER_DRY_RUN") == "true"


class TestInspect:
    """--inspect lists the objects of one document, without a config (#88)."""

    RESULT = {
        "file": "/p/a.FCStd",
        "units": {"length": "mm", "angle": "deg"},
        "objects": [
            {
                "name": "Body001",
                "label": "Sphere",
                "type_id": "PartDesign::Body",
                "bounding_box": {"min": [-50.0, -50.0, -50.0], "max": [50.0, 50.0, 50.0]},
                "ExportTo3MF": True,
                "ExportCount": 2,
                "ExportRotation": {"axis": [0.0, 0.0, 1.0], "angle": 45.0},
            }
        ],
        "techdraw_pages": [{"name": "Page", "label": "My Drawing"}],
        "spreadsheets": [],
        "assemblies": [],
        "ambiguous": [
            {
                "identifier": "Sphere",
                "exported": {"name": "Sphere", "label": "Sphere001"},
                "others": [{"name": "Body001", "label": "Sphere"}],
            }
        ],
    }

    def _main(self, *argv, returncode=0, result=RESULT):
        def fake_run(cmd, env, **kwargs):
            self.env, self.cmd, self.kwargs = env, cmd, kwargs
            if result:
                Path(env["FREECAD_TOOLS_INSPECT_RESULT"]).write_text(json.dumps(result), encoding="utf-8")
            return type("Result", (), {"returncode": returncode})()

        with (
            patch.object(sys, "argv", ["export.py", *argv]),
            patch("export.subprocess.run", side_effect=fake_run),
            patch("export.discover_config_file", side_effect=AssertionError("inspect must not look for a config")),
            patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
        ):
            with pytest.raises(SystemExit):
                export_cli.main()
        return mock_exit.call_args.args[0]

    def test_json_is_the_only_stdout(self, capsys, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        assert self._main("--inspect", "a.FCStd", "--json", "-v") == 0

        assert json.loads(capsys.readouterr().out) == self.RESULT
        assert self.env["FREECAD_TOOLS_INSPECT"] == str(Path.cwd() / "a.FCStd")
        assert self.env["FREECAD_TOOLS_LOG_LEVEL"] == "DEBUG"
        assert len(self.cmd) == 2  # freecadcmd takes no arguments
        assert "stdout" in self.kwargs  # output of the child must not reach stdout
        assert not Path(self.env["FREECAD_TOOLS_INSPECT_RESULT"]).exists()
        assert list(tmp_path.iterdir()) == []

    def test_text_output(self, capsys):
        assert self._main("--inspect", "a.FCStd") == 0

        lines = capsys.readouterr().out.splitlines()
        assert (
            "  Sphere (Body001): PartDesign::Body, X -50.00 to 50.00, Y -50.00 to 50.00, Z -50.00 to 50.00, "
            "ExportTo3MF=True, ExportCount=2, ExportRotation=45 deg around [0, 0, 1]"
        ) in lines
        assert "  My Drawing (Page)" in lines
        assert "  'Sphere': uses Sphere001 (Sphere), not Sphere (Body001)" in lines
        assert lines.count("  (none)") == 2

    def test_failure_keeps_the_exit_code_and_prints_nothing(self, capsys):
        assert self._main("--inspect", "a.FCStd", "--json", returncode=1, result=None) == 1
        assert capsys.readouterr().out == ""

    def test_missing_result_fails(self, capsys, caplog):
        with caplog.at_level(logging.ERROR):
            assert self._main("--inspect", "a.FCStd", result=None) == 1
        assert capsys.readouterr().out == ""
        assert "no result" in caplog.text

    @pytest.mark.parametrize(
        "extra",
        [
            ["config.yml"],
            ["--config", "c.yml"],
            ["--dry-run"],
            ["--slicer-dry-run"],
            ["--name", "x"],
            ["--list-exports"],
            ["--gui-only"],
            ["--screenshots-only"],
            ["--output-root", "out"],
            ["--batch", "b.yml"],
            ["--doctor"],
            ["--printables"],
        ],
    )
    def test_rejects_other_modes(self, extra, capsys):
        with patch.object(sys, "argv", ["export.py", "--inspect", "a.FCStd", *extra]):
            with patch("sys.exit", side_effect=SystemExit), pytest.raises(SystemExit):
                export_cli.parse_args()
        assert "--inspect cannot be combined with" in capsys.readouterr().err

    def test_json_needs_doctor_or_inspect(self, capsys):
        with patch.object(sys, "argv", ["export.py", "--json"]):
            with patch("sys.exit", side_effect=SystemExit), pytest.raises(SystemExit):
                export_cli.parse_args()
        assert "--json requires --doctor or --inspect" in capsys.readouterr().err


@pytest.mark.skipif(os.name == "nt", reason="the fake freecadcmd is a shell script")
@pytest.mark.parametrize(("exit_code", "shown"), [(1, True), (0, False)])
def test_errors_of_freecadcmd_are_shown_at_log_level_error(tmp_path, exit_code, shown):
    """fc_export.py logged the output of freecadcmd at INFO, so a failed run printed nothing."""
    freecadcmd = tmp_path / "freecadcmd"
    freecadcmd.write_text(f"#!/bin/sh\necho 'ERROR - body not found' >&2\nexit {exit_code}\n")
    freecadcmd.chmod(0o755)
    script = Path(__file__).parent.parent / "tools" / "fc_export.py"
    env = {**os.environ, "FREECAD_CMD": str(freecadcmd), "FREECAD_TOOLS_LOG_LEVEL": "ERROR"}
    env.pop("FREECAD_TOOLS_TEST_MODE", None)  # conftest.py sets it, and it skips freecadcmd

    result = subprocess.run([sys.executable, str(script)], cwd=tmp_path, env=env, capture_output=True, text=True)

    assert result.returncode == exit_code
    assert ("body not found" in result.stderr) is shown
