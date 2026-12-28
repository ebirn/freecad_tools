#!/usr/bin/env python3
"""Keep the documented examples correct (issue #63). Needs no FreeCAD.

- README `export:` examples and examples/config.yml pass the config validation of load_config().
- Workflow files named in README.md and AGENTS.md exist.
- Caller workflows in examples/workflows/ use only existing reusable workflows and inputs,
  and grant the permissions the called jobs need.
- The README input tables list every workflow_call input with its default.
"""

import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import fc_export  # noqa: E402

README = (ROOT / "README.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
CALLERS_DIR = ROOT / "examples" / "workflows"
REUSABLE = ["reusable-build-3mf-artifacts.yml", "reusable-publish-release.yml"]
LEVELS = {"none": 0, "read": 1, "write": 2}


def _yaml_blocks(text):
    return re.findall(r"^```ya?ml\n(.*?)^```", text, flags=re.S | re.M)


def _readme_export_configs():
    configs = []
    for block in _yaml_blocks(README):
        data = yaml.safe_load(block)
        if isinstance(data, dict) and "export" in data:
            configs.append(data)
    return configs


def _validate_item(item):
    """Run the per-item checks that fc_export.load_config() runs."""
    ok, _, msg = fc_export.validate_body_source_config(item)
    assert ok, msg
    ok, msg = fc_export.validate_slicer_config(item)
    assert ok, msg
    ok, msg = fc_export.validate_gui_source_config(item)
    assert ok, msg


def _load_workflow(path):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    # PyYAML reads an unquoted `on:` key as boolean True
    data["on"] = data.pop(True, data.get("on"))
    return data


def _call_inputs(name):
    return _load_workflow(WORKFLOWS_DIR / name)["on"]["workflow_call"]["inputs"]


def _required_permissions(name):
    """Union of job permissions in a reusable workflow, including local nested calls."""
    needed = {"contents": "read"}  # actions/checkout
    for job in _load_workflow(WORKFLOWS_DIR / name)["jobs"].values():
        for scope, level in (job.get("permissions") or {}).items():
            if LEVELS[level] > LEVELS[needed.get(scope, "none")]:
                needed[scope] = level
        uses = job.get("uses", "")
        if uses.startswith("./.github/workflows/"):
            for scope, level in _required_permissions(Path(uses).name).items():
                if LEVELS[level] > LEVELS[needed.get(scope, "none")]:
                    needed[scope] = level
    return needed


def _caller_files():
    return sorted(CALLERS_DIR.glob("*.yml"))


# --- config examples -------------------------------------------------------


def test_readme_has_export_examples():
    assert len(_readme_export_configs()) >= 10


@pytest.mark.parametrize("index", range(len(_readme_export_configs())))
def test_readme_export_example_validates(index):
    for item in _readme_export_configs()[index]["export"]:
        _validate_item(item)


def test_examples_config_validates():
    config = yaml.safe_load((ROOT / "examples" / "config.yml").read_text(encoding="utf-8"))
    for item in config["export"]:
        _validate_item(item)


def test_readme_documents_gui_source_keys():
    for key in ("techdraw_source", "screenshot_source"):
        assert re.search(rf"^\|\s*`{key}`\s*\|", README, flags=re.M), f"no reference row for {key}"


# --- file and command references ------------------------------------------


@pytest.mark.parametrize("doc_name", ["README.md", "AGENTS.md"])
def test_referenced_workflow_files_exist(doc_name):
    text = (ROOT / doc_name).read_text(encoding="utf-8")
    names = set(re.findall(r"\.github/workflows/([\w.-]+\.ya?ml)", text))
    names |= set(re.findall(r"\b(reusable-[\w-]+\.ya?ml)", text))
    assert names
    missing = sorted(n for n in names if not (WORKFLOWS_DIR / n).exists())
    assert not missing, f"{doc_name} names missing workflow files: {missing}"


def test_referenced_example_files_exist():
    for doc in (README, AGENTS):
        for rel in set(re.findall(r"\b((?:examples|templates)/[\w./-]+\.\w+)", doc)):
            assert (ROOT / rel).exists(), f"missing file referenced in docs: {rel}"


def test_readme_job_names_exist():
    jobs = set()
    for name in REUSABLE:
        jobs |= set(_load_workflow(WORKFLOWS_DIR / name)["jobs"])
    for stale in ("publish-nightly-release", "publish-tagged-release"):
        assert stale not in README
    for job in re.findall(r"^\s*- `([\w-]+)(?: / [\w-]+)?`$", README, flags=re.M):
        assert job in jobs, f"README names unknown job {job}"


def test_no_invalid_pre_commit_install_option():
    for doc in (README, AGENTS):
        assert not re.search(r"pre-commit install[^\n]*--hook-stage", doc)


def test_readme_image_tags_match_build_workflow():
    # build-container-image.yml tags: <variant>-<sha|ref> and latest / freecad-latest
    tags = set(re.findall(r"ghcr\.io/ebirn/freecad_tools:([\w.<>-]+)", README))
    tags |= set(re.findall(r"`((?:slim|tools|freecad)-[\w.<>-]+)`", README))
    assert tags
    bad = sorted(t for t in tags if not re.fullmatch(r"latest|freecad-latest|(tools|freecad)-[\w.<>-]+", t))
    assert not bad, f"README names image tags the build does not create: {bad}"


def test_pre_commit_example_rev_is_a_release_tag():
    config = yaml.safe_load((ROOT / "examples" / "pre-commit-config.yaml.example").read_text(encoding="utf-8"))
    rev = config["repos"][0]["rev"]
    assert re.fullmatch(r"v\d+\.\d+\.\d+", rev), rev
    # v0.5.0 and older do not discover .freecad_tools/config.yml
    assert tuple(int(p) for p in rev[1:].split(".")) >= (0, 6, 0), rev


# --- caller workflows ------------------------------------------------------


def test_caller_examples_exist():
    assert {p.name for p in _caller_files()} == {"nightly.yml", "tag.yml", "ci.yml"}


@pytest.mark.parametrize("path", _caller_files(), ids=lambda p: p.name)
def test_caller_uses_existing_inputs_and_permissions(path):
    caller = _load_workflow(path)
    assert caller["on"], "caller needs an on: trigger"
    top_permissions = caller.get("permissions")
    calls = 0
    for job in caller["jobs"].values():
        match = re.fullmatch(r"ebirn/freecad_tools/\.github/workflows/([\w.-]+)@([\w./-]+)", job.get("uses", ""))
        if not match:
            continue
        calls += 1
        name = match.group(1)
        assert name in REUSABLE, name
        inputs = _call_inputs(name)
        unknown = sorted(set(job.get("with") or {}) - set(inputs))
        assert not unknown, f"{path.name}: unknown inputs for {name}: {unknown}"
        missing = sorted(k for k, v in inputs.items() if v.get("required") and k not in (job.get("with") or {}))
        assert not missing, f"{path.name}: required inputs missing: {missing}"
        granted = job.get("permissions", top_permissions)
        assert isinstance(granted, dict), f"{path.name}: set permissions explicitly"
        for scope, level in _required_permissions(name).items():
            assert LEVELS[granted.get(scope, "none")] >= LEVELS[level], f"{path.name}: needs {scope}: {level}"
    assert calls == 1


# --- input tables ----------------------------------------------------------


def _readme_input_table(workflow_name):
    """Rows of the first table after the heading 'Inputs of `<workflow_name>`'."""
    heading = re.search(rf"^#+ Inputs of `{re.escape(workflow_name)}`$", README, flags=re.M)
    assert heading, f"README has no heading 'Inputs of `{workflow_name}`'"
    rows = {}
    started = False
    for line in README[heading.end() :].lstrip("\n").splitlines():
        if not line.startswith("|"):
            if started:
                break
            continue
        started = True
        cells = [c.strip() for c in line.strip("|").split("|")]
        match = re.fullmatch(r"`([\w-]+)`", cells[0])
        if match:
            rows[match.group(1)] = cells[1]
    return rows


def _doc_default(value):
    if isinstance(value, bool):
        value = str(value).lower()
    return f"`{value}`" if value != "" else '`""`'


@pytest.mark.parametrize("workflow_name", REUSABLE)
def test_readme_input_table_matches_workflow(workflow_name):
    rows = _readme_input_table(workflow_name)
    inputs = _call_inputs(workflow_name)
    assert sorted(rows) == sorted(inputs)
    for name, spec in inputs.items():
        assert rows[name] == _doc_default(spec.get("default", "")), f"{workflow_name}: default of {name}"
