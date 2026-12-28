#!/usr/bin/env python3
"""Tests for the JSON Schema of .freecad_tools/config.yml (#48)."""

import json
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
LEGACY_FIXTURES = sorted((_test_dir / "fixtures" / "legacy_configs").rglob("*.yml"))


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
    [_repo_root / "examples" / "config.yml", _test_dir / "export_test_config.yml", *LEGACY_FIXTURES],
    ids=lambda p: str(p.relative_to(_repo_root)),
)
def test_existing_configs_are_valid(path):
    assert _errors(yaml.safe_load(path.read_text())) == []


@pytest.mark.parametrize("config", _readme_configs(), ids=lambda c: str(c.get("export", c.get("macros")))[:40])
def test_readme_examples_are_valid(config):
    assert _errors(config) == []


def test_rejects_unknown_top_level_key():
    errors = _errors({"exports": []})
    assert errors
    assert "'exports' was unexpected" in errors[0].message


def test_rejects_bad_body_source():
    config = _valid_item()
    config["export"][0]["body_source"] = "bodies"
    errors = _errors(config)
    assert [list(e.absolute_path) for e in errors] == [["export", 0, "body_source"]]


@pytest.mark.parametrize(
    "rotation",
    [{"axis": [0, 0, 1]}, {"axis": [0, 1], "angle": 45}, {"axis": [0, 0, 1], "angle": "45"}, [0, 45]],
)
def test_rejects_malformed_rotation(rotation):
    errors = _errors(_valid_item(bodies=["Body", {"body": "Body", "rotation": rotation}]))
    assert errors
    assert all(list(e.absolute_path)[:4] == ["export", 0, "bodies", 1] for e in errors)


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
        assert "export[0].body_source: 'bodies' is not one of ['config', 'properties']" in caplog.text
        run.assert_called_once()  # existing fc_export checks still run

    def test_dry_run_passes_valid_config(self, caplog):
        code, run = self._run_dry_run(_repo_root / "examples" / "config.yml")

        assert code == 0
        assert not [r for r in caplog.records if r.levelname == "ERROR"]
        run.assert_called_once()

    def test_dry_run_keeps_fc_export_failure(self):
        code, _ = self._run_dry_run(_repo_root / "examples" / "config.yml", returncode=1)
        assert code == 1
