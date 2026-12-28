#!/usr/bin/env python3
"""Backward-compatibility regression suite for legacy config formats (#50).

Each fixture in tests/fixtures/legacy_configs/ pins one historical config format. These tests lock in the
current observable behaviour (discovery, output paths, body resolution, deprecation warnings). If one fails,
a change broke configs that consumer repos still use: update the README compatibility table on purpose or
revert the change.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_test_dir = Path(__file__).parent
_repo_root = _test_dir.parent
sys.path.insert(0, str(_repo_root / "tools"))

import export as export_cli  # noqa: E402
import fc_export  # noqa: E402

from tests.test_generate_variant_configs import FakeDocument, import_generate_variant_configs  # noqa: E402

FIXTURES = _test_dir / "fixtures" / "legacy_configs"
# Same lookup as fc_export.py: --dry-run re-executes fc_export.py in freecadcmd and exits 1 without it.
_FREECADCMD_PATHS = [
    "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd",
    "/opt/freecad/usr/bin/freecadcmd",
    "/opt/freecad/bin/freecadcmd",
    "/usr/bin/freecadcmd",
    "/usr/local/bin/freecadcmd",
]
HAS_FREECADCMD = any(os.path.exists(p) for p in _FREECADCMD_PATHS) or bool(shutil.which("freecadcmd"))


def _raise_exit(code=0):
    raise SystemExit(code)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Return a helper that copies a fixture into an isolated project dir with a dummy source file."""
    monkeypatch.setattr(sys, "exit", _raise_exit)

    def _make(fixture_name):
        src = FIXTURES / fixture_name
        root = tmp_path / "project"
        if src.is_dir():
            shutil.copytree(src, root)
        else:
            root.mkdir()
            shutil.copy(src, root / src.name)
        (root / "part.FCStd").write_bytes(b"")
        return root

    return _make


def _load(monkeypatch, config_file, project_root):
    monkeypatch.setattr(fc_export, "CONFIG_FILE", str(config_file) if config_file else None)
    monkeypatch.setattr(fc_export, "PROJECT_ROOT", str(project_root) if project_root else None)
    monkeypatch.setattr(fc_export, "output_root_override", None)
    return fc_export.load_config()


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]


class TestLegacyConfigLocations:
    @pytest.mark.parametrize(
        ("fixture", "relpath"),
        [
            ("root_export_config", "export_config.yml"),
            ("freecad_tools_export_yml", ".freecad_tools/export.yml"),
        ],
    )
    def test_legacy_location_is_discovered(self, project, fixture, relpath):
        root = project(fixture)
        expected = (root / relpath).resolve()

        assert export_cli.discover_config_file(root) == expected
        assert Path(fc_export.discover_config_file(str(root))).resolve() == expected

    @pytest.mark.parametrize(
        ("fixture", "name"),
        [
            ("root_export_config", "legacy_root"),
            ("freecad_tools_export_yml", "legacy_export_yml"),
        ],
    )
    def test_legacy_location_resolves_paths_from_project_root(self, project, monkeypatch, caplog, fixture, name):
        root = project(fixture)
        monkeypatch.chdir(root)

        exports = _load(monkeypatch, None, None)

        assert [e["name"] for e in exports] == [name]
        assert Path(exports[0]["source"]).resolve() == (root / "part.FCStd").resolve()
        assert Path(exports[0]["output"]).resolve() == (root / "prints" / f"{name}.3mf").resolve()
        assert not any("body_source" in w for w in _warnings(caplog))

    @pytest.mark.parametrize(
        ("with_config_yml", "winner"),
        [(True, ".freecad_tools/config.yml"), (False, ".freecad_tools/export.yml")],
    )
    def test_discovery_order(self, project, with_config_yml, winner):
        root = project("freecad_tools_export_yml")
        shutil.copy(FIXTURES / "root_export_config" / "export_config.yml", root / "export_config.yml")
        if with_config_yml:
            (root / ".freecad_tools" / "config.yml").write_text("export: []\n")
        expected = (root / winner).resolve()

        assert export_cli.discover_config_file(root) == expected
        assert Path(fc_export.discover_config_file(str(root))).resolve() == expected


class TestBodySourceInference:
    def test_bodies_without_body_source_infers_config_with_warning(self, project, monkeypatch, caplog):
        root = project("bodies_without_body_source.yml")

        exports = _load(monkeypatch, root / "bodies_without_body_source.yml", root)

        assert exports[0]["_body_source"] == "config"
        assert exports[0]["bodies"] == ["Body", "Body001"]
        assert any("body_source not specified, inferring 'config'" in w for w in _warnings(caplog))

    def test_empty_bodies_without_body_source_infers_properties_with_warning(self, project, monkeypatch, caplog):
        root = project("empty_bodies_without_body_source.yml")

        exports = _load(monkeypatch, root / "empty_bodies_without_body_source.yml", root)

        assert exports[0]["_body_source"] == "properties"
        assert any("defaulting to 'properties' mode" in w for w in _warnings(caplog))


class TestRotationFormats:
    def test_euler_and_axis_angle_rotations_parse(self, project, monkeypatch, caplog):
        root = project("rotation_formats.yml")

        exports = _load(monkeypatch, root / "rotation_formats.yml", root)
        parsed = fc_export.parse_body_specs(exports[0]["bodies"])

        assert parsed == [
            ("Body", None, None),
            ("Body", [0, 0, 45], None),
            ("Body", {"axis": [0, 0, 1], "angle": 225}, [10, 0, 0]),
        ]
        assert not any("Invalid rotation" in w for w in _warnings(caplog))


class TestBomFormats:
    def test_bom_single_mapping_output_is_resolved(self, project, monkeypatch):
        root = project("bom_single_mapping.yml")

        exports = _load(monkeypatch, root / "bom_single_mapping.yml", root)

        bom = exports[0]["bom"]
        assert isinstance(bom, dict)
        assert Path(bom["output"]) == root / "docs" / "bom.csv"
        assert bom["fields"] == ["material"]

    def test_bom_list_is_kept_as_list(self, project, monkeypatch):
        root = project("bom_list.yml")

        exports = _load(monkeypatch, root / "bom_list.yml", root)

        bom = exports[0]["bom"]
        assert [b["assembly"] for b in bom] == ["AssemblyA", "AssemblyB"]
        # Each entry is resolved like the single-mapping form: below the output root (here the project root).
        assert [b["output"] for b in bom] == [str(root / "docs" / "bom_a.csv"), str(root / "docs" / "bom_b.csv")]


class TestRemovedFormats:
    def test_param1_name_style_is_rejected_with_message(self, monkeypatch, capsys):
        config = yaml.safe_load((FIXTURES / "generate_variant_configs_param1.yml").read_text())
        section = config["macros"]["generate_variant_configs"]
        doc = FakeDocument()
        module = import_generate_variant_configs(monkeypatch, doc=doc)

        assert module.build_parameter_lists(section) == {}
        module.generate_variant_combinations(section)

        assert doc.sheet is None
        out = capsys.readouterr().out
        assert "param1_name/param1_values format was removed in v0.6.0" in out
        assert "'parameters' list" in out


@pytest.mark.skipif(not HAS_FREECADCMD, reason="--dry-run re-executes fc_export.py in freecadcmd")
class TestDryRunCli:
    @pytest.mark.parametrize(
        ("fixture", "expected_warning"),
        [
            ("root_export_config", None),
            ("freecad_tools_export_yml", None),
            ("bodies_without_body_source.yml", "inferring 'config'"),
            ("empty_bodies_without_body_source.yml", "defaulting to 'properties' mode"),
            ("rotation_formats.yml", None),
            # bom_list.yml is not here: the dry run checks that the named assemblies exist (#62),
            # and the example file has none. TestBomFormats covers the list format.
        ],
    )
    def test_dry_run_accepts_legacy_config(self, project, fixture, expected_warning):
        root = project(fixture)
        # The dry run opens the source file and checks the body names (#62), so it needs a real document.
        shutil.copy(_repo_root / "examples" / "example.FCStd", root / "part.FCStd")
        cmd = [sys.executable, str(_repo_root / "tools" / "export.py"), "--dry-run"]
        if not (FIXTURES / fixture).is_dir():
            cmd.append(fixture)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FREECAD_TOOLS_")}

        result = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=300)
        output = result.stdout + result.stderr

        assert result.returncode == 0, output
        assert "Config validation passed" in output
        if expected_warning:
            assert expected_warning in output
