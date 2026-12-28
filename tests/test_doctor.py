"""Unit tests for `freecad-export --doctor` (tools/doctor.py). No FreeCAD required."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import doctor  # noqa: E402
import export as export_cli  # noqa: E402

FREECADCMD = "/opt/freecad/usr/bin/freecadcmd"


def _by_name(checks):
    return {c["name"]: c for c in checks}


@pytest.fixture
def freecad_present():
    version = MagicMock(returncode=0, stdout="FreeCAD 1.0.2 Revision: 39319 (Git)\n", stderr="")
    with (
        patch("doctor.binary_discovery.find_freecadcmd", return_value=FREECADCMD),
        patch("doctor.subprocess.run", return_value=version) as run,
    ):
        yield run


@pytest.fixture
def freecad_absent():
    with patch("doctor.binary_discovery.find_freecadcmd", return_value=None):
        yield


@pytest.fixture
def no_optional_binaries():
    with (
        patch("doctor.binary_discovery.find_freecad_gui_binary", return_value=None),
        patch("doctor.binary_discovery.find_slicer_binary", return_value=None),
    ):
        yield


def _fake_lib3mf(version=(2, 5, 0)):
    mod = MagicMock()
    mod.get_wrapper.return_value.GetLibraryVersion.return_value = version
    return mod


def _run_cli(argv, capsys):
    with (
        patch.object(sys, "argv", ["export.py", *argv]),
        patch("export.subprocess") as export_subprocess,
        patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
        pytest.raises(SystemExit),
    ):
        export_cli.main()
    export_subprocess.run.assert_not_called()  # doctor never starts an export
    return mock_exit.call_args.args[0], capsys.readouterr().out


class TestChecks:
    def test_freecadcmd_missing_has_hint_and_fails(self, freecad_absent, no_optional_binaries):
        checks = _by_name(doctor.run_checks(None))
        assert checks["freecadcmd"]["status"] == "missing"
        assert "FREECAD_CMD" in checks["freecadcmd"]["hint"]
        assert doctor.exit_code(checks.values()) == 1

    def test_freecadcmd_present_reports_version(self, freecad_present, no_optional_binaries):
        checks = _by_name(doctor.run_checks(None))
        assert checks["freecadcmd"]["status"] == "ok"
        assert FREECADCMD in checks["freecadcmd"]["detail"]
        assert "FreeCAD 1.0.2" in checks["freecadcmd"]["detail"]
        assert freecad_present.call_args.args[0] == [FREECADCMD, "--version"]

    def test_freecadcmd_version_failure_still_ok(self, no_optional_binaries):
        with (
            patch("doctor.binary_discovery.find_freecadcmd", return_value=FREECADCMD),
            patch("doctor.subprocess.run", side_effect=OSError("boom")),
        ):
            check = _by_name(doctor.run_checks(None))["freecadcmd"]
        assert check["status"] == "ok"
        assert "version unknown" in check["detail"]

    def test_python_version(self):
        assert doctor.check_python((3, 12, 1))["status"] == "ok"
        old = doctor.check_python((3, 9, 7))
        assert old["status"] == "missing"
        assert "3.10" in old["hint"]

    def test_lib3mf_present(self, freecad_present, no_optional_binaries):
        with patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}):
            check = _by_name(doctor.run_checks(None))["lib3mf"]
        assert check["status"] == "ok"
        assert "2.5.0" in check["detail"]

    def test_lib3mf_absent_without_config_is_warning(self, freecad_present, no_optional_binaries):
        with patch.dict(sys.modules, {"lib3mf": None}):
            checks = doctor.run_checks(None)
        assert _by_name(checks)["lib3mf"]["status"] == "warn"
        assert doctor.exit_code(checks) == 0

    def test_optional_gui_and_slicers_warn_without_config(self, freecad_present, no_optional_binaries):
        checks = doctor.run_checks(None)
        by_name = _by_name(checks)
        assert by_name["freecad_gui"]["status"] == "warn"
        assert "FREECAD_GUI_BINARY" in by_name["freecad_gui"]["hint"]
        assert by_name["slicer_prusa"]["status"] == "warn"
        assert by_name["slicer_orca"]["status"] == "warn"
        assert by_name["config"]["status"] == "warn"
        assert doctor.exit_code(checks) == 0

    def test_found_optional_binaries_ok(self, freecad_present):
        with (
            patch("doctor.binary_discovery.find_freecad_gui_binary", return_value="/usr/bin/freecad"),
            patch("doctor.binary_discovery.find_slicer_binary", return_value="/usr/bin/prusa-slicer"),
        ):
            by_name = _by_name(doctor.run_checks(None))
        assert by_name["freecad_gui"] == {
            "name": "freecad_gui",
            "status": "ok",
            "detail": "/usr/bin/freecad",
            "hint": "",
        }
        assert by_name["slicer_prusa"]["status"] == "ok"


class TestConfig:
    def test_missing_config_path_fails(self, tmp_path, freecad_present, no_optional_binaries):
        checks = doctor.run_checks(tmp_path / "nope.yml")
        assert _by_name(checks)["config"]["status"] == "missing"
        assert doctor.exit_code(checks) == 1

    def test_unparsable_config_fails(self, tmp_path, freecad_present, no_optional_binaries):
        cfg = tmp_path / "config.yml"
        cfg.write_text("export: [\n", encoding="utf-8")
        check = _by_name(doctor.run_checks(cfg))["config"]
        assert check["status"] == "missing"
        assert "parse" in check["detail"].lower()

    def test_config_must_be_mapping(self, tmp_path, freecad_present, no_optional_binaries):
        cfg = tmp_path / "config.yml"
        cfg.write_text("- a\n- b\n", encoding="utf-8")
        assert _by_name(doctor.run_checks(cfg))["config"]["status"] == "missing"

    def test_valid_config_reports_items_and_requires_lib3mf(self, tmp_path, freecad_present, no_optional_binaries):
        cfg = tmp_path / "config.yml"
        cfg.write_text("export:\n  - name: a\n  - name: b\n", encoding="utf-8")
        with patch.dict(sys.modules, {"lib3mf": None}):
            checks = doctor.run_checks(cfg)
        by_name = _by_name(checks)
        assert by_name["config"]["status"] == "ok"
        assert str(cfg) in by_name["config"]["detail"]
        assert "2 export item" in by_name["config"]["detail"]
        assert by_name["lib3mf"]["status"] == "missing"
        # GUI not needed by this config: still only a warning, and no generic slicer checks
        assert by_name["freecad_gui"]["status"] == "warn"
        assert "slicer_prusa" not in by_name
        assert doctor.exit_code(checks) == 1

    def test_config_with_gui_tasks_requires_gui_binary(self, tmp_path, freecad_present, no_optional_binaries):
        cfg = tmp_path / "config.yml"
        cfg.write_text("export:\n  - name: a\n    techdraw:\n      enabled: true\n", encoding="utf-8")
        with patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}):
            checks = doctor.run_checks(cfg)
        assert _by_name(checks)["freecad_gui"]["status"] == "missing"
        assert doctor.exit_code(checks) == 1

    def test_config_with_enabled_slicer_requires_it(self, tmp_path, freecad_present):
        cfg = tmp_path / "config.yml"
        cfg.write_text(
            "export:\n  - name: a\n    slicer:\n      enabled: true\n      engine: orca\n      binary: /x/orca\n"
            "  - name: b\n    slicer:\n      enabled: false\n      engine: prusa\n",
            encoding="utf-8",
        )
        with (
            patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}),
            patch("doctor.binary_discovery.find_freecad_gui_binary", return_value=None),
            patch("doctor.binary_discovery.find_slicer_binary", return_value="/x/orca") as find,
            patch("doctor.os.path.exists", side_effect=lambda p: str(p) == str(cfg)),
            patch("doctor.shutil.which", return_value=None),
        ):
            checks = doctor.run_checks(cfg)
        by_name = _by_name(checks)
        find.assert_called_once_with("orca", binary_override="/x/orca")
        # configured override does not exist on disk -> required check fails
        assert by_name["slicer_orca"]["status"] == "missing"
        assert "slicer_prusa" not in by_name
        assert doctor.exit_code(checks) == 1

    def test_non_utf8_config_is_invalid(self, tmp_path, freecad_present, no_optional_binaries):
        cfg = tmp_path / "config.yml"
        cfg.write_bytes(b"export:\n  - name: caf\xe9\n")
        check = _by_name(doctor.run_checks(cfg))["config"]
        assert check["status"] == "missing"
        assert str(cfg) in check["detail"]

    @pytest.mark.parametrize("engine_line", ["      engine: [prusa]\n", "", "      engine: cura\n"])
    def test_invalid_or_missing_slicer_engine_is_config_problem(
        self, tmp_path, freecad_present, no_optional_binaries, engine_line
    ):
        cfg = tmp_path / "config.yml"
        cfg.write_text("export:\n  - name: a\n    slicer:\n      enabled: true\n" + engine_line, encoding="utf-8")
        with patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}):
            checks = doctor.run_checks(cfg)
        by_name = _by_name(checks)
        assert by_name["config"]["status"] == "missing"
        assert "slicer.engine must be one of: prusa, orca" in by_name["config"]["detail"]
        # no per-item slicer check (e.g. "slicer_None"); only the generic optional ones for an unusable config
        slicer_checks = {n: c["status"] for n, c in by_name.items() if n.startswith("slicer_")}
        assert slicer_checks == {"slicer_prusa": "warn", "slicer_orca": "warn"}
        assert doctor.exit_code(checks) == 1

    @pytest.mark.parametrize("extra", ["      dry_run: true\n", "      run_after_export: false\n"])
    def test_slicer_not_run_by_export_is_only_warning(self, tmp_path, freecad_present, no_optional_binaries, extra):
        cfg = tmp_path / "config.yml"
        cfg.write_text(
            "export:\n  - name: a\n    slicer:\n      enabled: true\n      engine: orca\n" + extra, encoding="utf-8"
        )
        with patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}):
            checks = doctor.run_checks(cfg)
        assert _by_name(checks)["slicer_orca"]["status"] == "warn"
        assert doctor.exit_code(checks) == 0

    def test_slicer_required_if_any_item_runs_it(self, tmp_path, freecad_present, no_optional_binaries):
        cfg = tmp_path / "config.yml"
        cfg.write_text(
            "export:\n"
            "  - name: a\n    slicer:\n      enabled: true\n      engine: orca\n      dry_run: true\n"
            "  - name: b\n    slicer:\n      enabled: true\n      engine: orca\n",
            encoding="utf-8",
        )
        with patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}):
            checks = doctor.run_checks(cfg)
        assert [c["status"] for c in checks if c["name"] == "slicer_orca"] == ["missing"]


class TestFreecadcmdEdgeCases:
    def test_non_utf8_version_output(self, no_optional_binaries):
        version = MagicMock(returncode=0, stdout=None, stderr=None)

        def fake_run(cmd, **kwargs):
            raw = b"FreeCAD 1.0 \xff\xfe build\n"
            if kwargs.get("text") or kwargs.get("encoding"):
                version.stdout = raw.decode(kwargs.get("encoding") or "utf-8", kwargs.get("errors") or "strict")
            else:
                version.stdout = raw
            return version

        with (
            patch("doctor.binary_discovery.find_freecadcmd", return_value=FREECADCMD),
            patch("doctor.subprocess.run", side_effect=fake_run),
        ):
            check = _by_name(doctor.run_checks(None))["freecadcmd"]
        assert check["status"] == "ok"
        assert "FreeCAD 1.0" in check["detail"]

    def test_non_executable_freecad_cmd_is_not_ok(self, tmp_path, monkeypatch, no_optional_binaries):
        bad = tmp_path / "freecadcmd"
        bad.write_text("", encoding="utf-8")
        bad.chmod(0o644)
        monkeypatch.setenv("FREECAD_CMD", str(bad))
        with (
            patch("binary_discovery.os.path.exists", side_effect=lambda p: p == str(bad)),
            patch("binary_discovery.shutil.which", return_value=None),
        ):
            check = _by_name(doctor.run_checks(None))["freecadcmd"]
        assert check["status"] == "missing"


class TestCli:
    def test_json_without_doctor_is_an_error(self, capsys):
        with (
            patch.object(sys, "argv", ["export.py", "--json"]),
            patch("export.subprocess") as export_subprocess,
            patch("export.sys.exit", side_effect=SystemExit) as mock_exit,
            pytest.raises(SystemExit),
        ):
            export_cli.main()
        export_subprocess.run.assert_not_called()
        assert mock_exit.call_args.args[0] == 2
        assert "--doctor" in capsys.readouterr().err

    def test_doctor_json_without_config_file(self, tmp_path, monkeypatch, capsys, freecad_present):
        monkeypatch.chdir(tmp_path)
        monkeypatch.delenv("FREECAD_TOOLS_PROJECT_ROOT", raising=False)
        with patch.dict(sys.modules, {"lib3mf": _fake_lib3mf()}):
            code, out = _run_cli(["--doctor", "--json"], capsys)
        checks = json.loads(out)
        assert isinstance(checks, list)
        assert {c["name"] for c in checks} >= {"python", "freecadcmd", "freecad_gui", "lib3mf", "config"}
        for c in checks:
            assert set(c) == {"name", "status", "detail", "hint"}
            assert c["status"] in ("ok", "warn", "missing")
        assert code == 0

    def test_doctor_json_freecad_absent_exits_nonzero(self, tmp_path, monkeypatch, capsys, freecad_absent):
        monkeypatch.chdir(tmp_path)
        code, out = _run_cli(["--doctor", "--json"], capsys)
        assert _by_name(json.loads(out))["freecadcmd"]["status"] == "missing"
        assert code == 1

    def test_doctor_with_config_flag_validates_it(self, tmp_path, monkeypatch, capsys, freecad_present):
        monkeypatch.chdir(tmp_path)
        cfg = tmp_path / "my.yml"
        cfg.write_text("export: []\n", encoding="utf-8")
        code, out = _run_cli(["--doctor", "--json", "--config", str(cfg)], capsys)
        assert _by_name(json.loads(out))["config"]["status"] == "ok"

    def test_doctor_with_missing_config_flag_reports_instead_of_aborting(
        self, tmp_path, monkeypatch, capsys, freecad_present
    ):
        monkeypatch.chdir(tmp_path)
        code, out = _run_cli(["--doctor", "--json", "--config", str(tmp_path / "missing.yml")], capsys)
        assert _by_name(json.loads(out))["config"]["status"] == "missing"
        assert code == 1

    def test_doctor_human_report(self, tmp_path, monkeypatch, capsys, freecad_absent):
        monkeypatch.chdir(tmp_path)
        code, out = _run_cli(["--doctor"], capsys)
        assert "freecadcmd" in out
        assert "missing" in out
        assert "FREECAD_CMD" in out
        assert code == 1
