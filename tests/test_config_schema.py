#!/usr/bin/env python3
"""Tests for the JSON Schema of .freecad_tools/config.yml (#48)."""

import json
import logging
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import jsonschema
import pytest
import yaml

_test_dir = Path(__file__).parent
_repo_root = _test_dir.parent
sys.path.insert(0, str(_repo_root / "tools"))

import export as export_cli  # noqa: E402

SCHEMA_PATH = _repo_root / "tools" / "config.schema.json"
REMOVED_FORMAT = _test_dir / "fixtures" / "legacy_configs" / "generate_variant_configs_param1.yml"
LEGACY_FIXTURES = sorted(p for p in (_test_dir / "fixtures" / "legacy_configs").rglob("*.yml") if p != REMOVED_FORMAT)
TOLERATED = _test_dir / "fixtures" / "schema" / "tolerated_values.yml"


def _readme_configs():
    blocks = re.findall(r"```yaml\n(.*?)```", (_repo_root / "README.md").read_text(), re.S)
    configs = [yaml.safe_load(b) for b in blocks]
    return [c for c in configs if isinstance(c, dict) and ({"export", "macros"} & set(c))]


def _errors(config):
    schema = json.loads(SCHEMA_PATH.read_text())
    return list(jsonschema.Draft202012Validator(schema).iter_errors(config))


def _valid_item(**extra):
    return {"export": [{"name": "a", "source": "a.FCStd", "body_source": "config", "bodies": ["Body"], **extra}]}


def test_schema_is_valid_draft_2020_12():
    schema = json.loads(SCHEMA_PATH.read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"


@pytest.mark.parametrize(
    "path",
    [_repo_root / "examples" / "config.yml", _test_dir / "export_test_config.yml", *LEGACY_FIXTURES, TOLERATED],
    ids=lambda p: str(p.relative_to(_repo_root)),
)
def test_existing_configs_are_valid(path):
    assert _errors(yaml.safe_load(path.read_text())) == []


@pytest.mark.parametrize("config", _readme_configs(), ids=lambda c: str(c.get("export", c.get("macros")))[:40])
def test_readme_examples_are_valid(config):
    assert _errors(config) == []


def test_tolerated_values_fixture_loads_in_fc_export(tmp_path, monkeypatch):
    """The tolerated-values fixture must be accepted by load_config too, or it does not belong there."""
    import fc_export

    def _raise_exit(code=0):
        raise SystemExit(code)

    config_file = tmp_path / "config.yml"
    config_file.write_text(TOLERATED.read_text())
    (tmp_path / "part.FCStd").write_bytes(b"")
    monkeypatch.setattr(sys, "exit", _raise_exit)
    monkeypatch.setattr(fc_export, "CONFIG_FILE", str(config_file))
    monkeypatch.setattr(fc_export, "PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(fc_export, "output_root_override", None)

    exports = fc_export.load_config()

    assert exports[0]["_body_source"] == "config"


def _validate_text(tmp_path, text):
    config_file = tmp_path / "config.yml"
    config_file.write_text(text)
    return export_cli.validate_config_schema(config_file)


def test_rejects_unknown_top_level_key_and_names_x_prefix(tmp_path):
    errors = _validate_text(tmp_path, "exports: []\n")
    assert len(errors) == 1
    assert errors[0].startswith("<root>: 'exports' ")
    assert "x-" in errors[0]


def test_accepts_x_extension_keys():
    assert _errors({"x-anchors": {"source": "a.FCStd"}, "export": []}) == []


def test_rejects_removed_param1_name_format(tmp_path):
    errors = _validate_text(tmp_path, REMOVED_FORMAT.read_text())
    assert errors
    assert all(e.startswith("macros.generate_variant_configs.param") for e in errors)
    assert all("removed in v0.6.0" in e and "'parameters'" in e for e in errors)


def test_rejects_bad_body_source():
    config = _valid_item()
    config["export"][0]["body_source"] = "bodies"
    errors = _errors(config)
    assert [list(e.absolute_path) for e in errors] == [["export", 0, "body_source"]]


def test_rejects_techdraw_format_other_than_pdf():
    config = _valid_item(techdraw={"format": "svg"})
    errors = _errors(config)
    assert [list(e.absolute_path) for e in errors] == [["export", 0, "techdraw", "format"]]
    assert not _errors(_valid_item(techdraw={"format": "pdf"}))


@pytest.mark.parametrize(
    "rotation",
    [{"axis": [0, 0, 1]}, {"axis": [0, 1], "angle": 45}, {"axis": [0, 0, 1], "angle": "ninety"}, [0, 45]],
)
def test_rejects_malformed_rotation(rotation):
    errors = _errors(_valid_item(bodies=["Body", {"body": "Body", "rotation": rotation}]))
    assert errors
    assert all(list(e.absolute_path)[:4] == ["export", 0, "bodies", 1] for e in errors)


@pytest.mark.parametrize("plate", [{}, {"size": [180]}, {"size": [180, 0]}, {"size": "180x180"}, [180, 180]])
def test_rejects_malformed_plate(plate):
    config = _valid_item()
    config["export"][0]["plate"] = plate
    assert _errors(config)


def test_accepts_printables_section():
    config = _valid_item()
    config["printables"] = {"title": "Holder", "files": ["prints/*.3mf"], "tags": ["a"], "license": "CC-BY-4.0"}
    assert not _errors(config)
    config["printables"] = {"title": "Holder"}
    assert _errors(config)


def test_accepts_plate():
    config = _valid_item()
    config["export"][0]["plate"] = {"size": [180, 180.5]}
    assert not _errors(config)


def test_accepts_documents():
    documents = [{"source": "b.FCStd", "bodies": ["Lid", {"body": "Clip", "position": [10, 0, 0]}]}]
    assert not _errors(_valid_item(documents=documents))


@pytest.mark.parametrize(
    "documents",
    [
        [],
        "b.FCStd",
        [{"source": "b.FCStd"}],
        [{"bodies": ["Lid"]}],
        [{"source": "b.FCStd", "bodies": []}],
        [{"source": "b.FCStd", "bodies": ["Lid"], "output": "x.3mf"}],
        [{"source": "b.FCStd", "bodies": [{"body": "Lid", "rotation": [0, 45]}]}],
    ],
)
def test_rejects_malformed_documents(documents):
    errors = _errors(_valid_item(documents=documents))
    assert errors
    assert all(list(e.absolute_path)[:3] == ["export", 0, "documents"] for e in errors)


def test_validate_config_schema_reports_yaml_path(tmp_path):
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        "export:\n  - name: a\n    source: a.FCStd\n    bodies:\n      - Body\n      - Body\n"
        "      - body: Body\n        rotation: {axis: [0, 0, 1]}\n"
    )

    errors = export_cli.validate_config_schema(config_file)

    assert len(errors) == 1
    assert errors[0].startswith("export[0].bodies[2].rotation: ")


def test_validate_config_schema_reports_invalid_yaml(tmp_path):
    config_file = tmp_path / "config.yml"
    config_file.write_text("export: [\n")

    errors = export_cli.validate_config_schema(config_file)

    assert len(errors) == 1
    assert errors[0].startswith("<root>: invalid YAML:")


def test_validate_config_schema_accepts_valid_config():
    assert export_cli.validate_config_schema(_repo_root / "examples" / "config.yml") == []


def _raise_exit(code=0):
    raise SystemExit(code)


class TestDryRunSchemaCheck:
    @pytest.fixture(autouse=True)
    def _real_exit(self, monkeypatch):
        monkeypatch.setattr(sys, "exit", _raise_exit)

    def _run_dry_run(self, config_file, returncode=0):
        with (
            patch.object(sys, "argv", ["export.py", "--dry-run", str(config_file)]),
            patch("export.subprocess.run", return_value=MagicMock(returncode=returncode)) as run,
            pytest.raises(SystemExit) as exc,
        ):
            export_cli.main()
        return exc.value.code, run

    def test_dry_run_fails_and_logs_schema_error(self, tmp_path, caplog):
        config_file = tmp_path / "bad.yml"
        config_file.write_text("export:\n  - name: a\n    source: a.FCStd\n    body_source: bodies\n")

        code, run = self._run_dry_run(config_file)

        assert code != 0
        assert "export[0].body_source: 'bodies' is not one of ['config', 'properties', None]" in caplog.text
        run.assert_called_once()  # existing fc_export checks still run

    def test_dry_run_passes_valid_config(self, caplog):
        code, run = self._run_dry_run(_repo_root / "examples" / "config.yml")

        assert code == 0
        assert not [r for r in caplog.records if r.levelname == "ERROR"]
        run.assert_called_once()

    def test_dry_run_keeps_fc_export_failure(self):
        code, _ = self._run_dry_run(_repo_root / "examples" / "config.yml", returncode=1)
        assert code == 1

    def test_dry_run_without_jsonschema_warns_and_continues(self, tmp_path, caplog):
        config_file = tmp_path / "bad.yml"
        config_file.write_text("exports: []\n")

        with patch.dict(sys.modules, {"jsonschema": None}):
            code, run = self._run_dry_run(config_file)

        assert code == 0
        assert "Config schema check skipped: jsonschema is not installed" in caplog.text
        run.assert_called_once()

    def test_dry_run_skips_file_that_fc_export_ignores(self, tmp_path, caplog):
        config_file = tmp_path / "bad.YML"
        config_file.write_text("exports: []\n")

        code, _ = self._run_dry_run(config_file)

        assert code == 0
        assert "Config schema check skipped" in caplog.text
        assert "schema error" not in caplog.text

    def test_dry_run_validates_freecad_tools_config_env(self, tmp_path, monkeypatch, caplog):
        config_file = tmp_path / "env.yml"
        config_file.write_text("exports: []\n")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("FREECAD_TOOLS_CONFIG", str(config_file))
        monkeypatch.delenv("FREECAD_TOOLS_PROJECT_ROOT", raising=False)
        caplog.set_level(logging.INFO)

        with (
            patch.object(sys, "argv", ["export.py", "--dry-run"]),
            patch("export.subprocess.run", return_value=MagicMock(returncode=0)),
            pytest.raises(SystemExit) as exc,
        ):
            export_cli.main()

        assert exc.value.code == 1
        assert f"Config schema check: {config_file}" in caplog.text
        assert "'exports'" in caplog.text
