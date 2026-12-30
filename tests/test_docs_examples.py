#!/usr/bin/env python3
"""Keep the documented examples correct (issue #63). Needs no FreeCAD.

- README `export:` examples and examples/config.yml pass the config validation of load_config().
- Workflow files named in README.md and AGENTS.md exist.
- Caller workflows in examples/workflows/ use only existing reusable workflows and inputs,
  and grant the permissions the called jobs need.
- The README input tables list every workflow_call input with its default.
"""

import re
import subprocess
import sys
import textwrap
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
REUSABLE = ["reusable-build-3mf-artifacts.yml", "reusable-publish-release.yml", "reusable-diff-freecad.yml"]
LEVELS = {"none": 0, "read": 1, "write": 2}


def _yaml_blocks(text):
    """YAML code blocks, also those indented inside list items (dedented)."""
    blocks = re.findall(r"^( *)```ya?ml\n(.*?)^\1```", text, flags=re.S | re.M)
    return [textwrap.dedent(body) for _, body in blocks]


def _readme_export_configs():
    configs = []
    for block in _yaml_blocks(README):
        data = yaml.safe_load(block)
        if isinstance(data, dict) and "export" in data:
            configs.append(data)
    return configs


def _git_tags():
    """Tags of this repository; empty in a shallow clone (actions/checkout default).

    A shallow checkout of a tag holds only that tag, so its tag list is not complete either.
    """
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout.strip()
    if shallow == "true":
        return set()
    out = subprocess.run(["git", "tag"], cwd=ROOT, capture_output=True, text=True, check=False).stdout
    return set(out.split())


# No image was built for v0.6.0 (the build tagged it as main, fixed later by #53).
TAGS_WITHOUT_IMAGE = {"v0.6.0"}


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
    fences_with_export = [b for b in _yaml_blocks(README) if re.search(r"^\s*export:", b, flags=re.M)]
    raw_fences_with_export = re.findall(r"^\s*```ya?ml\n(?:(?!^\s*```).)*?^\s*export:", README, flags=re.S | re.M)
    assert len(_readme_export_configs()) >= len(fences_with_export) >= len(raw_fences_with_export)


@pytest.mark.parametrize("index", range(len(_readme_export_configs())))
def test_readme_export_example_validates(index):
    for item in _readme_export_configs()[index]["export"]:
        _validate_item(item)


@pytest.mark.parametrize("index", range(len(_readme_export_configs())))
def test_readme_export_example_sets_body_source(index):
    # Without body_source an item logs a deprecation warning (#132)
    missing = [item["name"] for item in _readme_export_configs()[index]["export"] if "body_source" not in item]
    assert not missing, f"README examples without body_source: {missing}"


def test_examples_config_validates():
    config = yaml.safe_load((ROOT / "examples" / "config.yml").read_text(encoding="utf-8"))
    for item in config["export"]:
        _validate_item(item)


def test_readme_documents_gui_source_keys():
    for key, options in (
        ("techdraw_source", fc_export.TECHDRAW_SOURCE_OPTIONS),
        ("screenshot_source", fc_export.SCREENSHOT_SOURCE_OPTIONS),
    ):
        values = re.findall(rf"^\|\s*`{key}`\s*\|\s*`(\w+)`\s*\|", README, flags=re.M)
        assert sorted(values) == sorted(options), f"{key} table values {values} != {options}"


# --- file and command references ------------------------------------------


@pytest.mark.parametrize("doc_name", ["README.md", "AGENTS.md"])
def test_referenced_workflow_files_exist(doc_name):
    text = (ROOT / doc_name).read_text(encoding="utf-8")
    names = set(re.findall(r"\.github/workflows/([\w.-]+\.ya?ml)", text))
    names |= set(re.findall(r"\b(reusable-[\w-]+\.ya?ml)", text))
    assert names
    missing = sorted(n for n in names if not (WORKFLOWS_DIR / n).exists())
    assert not missing, f"{doc_name} names missing workflow files: {missing}"
    # Bare `name.yml`: a workflow, a caller example, an example file, or a config discovery name
    known = {Path(c).name for c in fc_export.get_config_candidates()}
    for bare in set(re.findall(r"`([\w-]+\.ya?ml)`", text)) - known:
        assert any((d / bare).exists() for d in (WORKFLOWS_DIR, CALLERS_DIR, ROOT / "examples")), bare


def test_referenced_example_files_exist():
    for doc in (README, AGENTS):
        for rel in set(re.findall(r"\b((?:examples|templates)/[\w./-]+\.\w+)", doc)):
            assert (ROOT / rel).exists(), f"missing file referenced in docs: {rel}"


def test_only_allowed_markdown_files():
    assert not (ROOT / "CLAUDE.md").exists()
    result = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        pytest.skip("not a git checkout")
    docs = {"README.md", "AGENTS.md", "TODO.md", "CHANGELOG.md"}
    # Markdown that is not documentation (see AGENTS.md "Documentation rules")
    data = {"examples/INSTRUCTIONS.md", ".claude/skills/setup-mcp-servers/SKILL.md"}
    assert set(result.stdout.split()) == docs | data


def _github_anchors(text):
    """Heading anchors as GitHub makes them: lowercase, punctuation removed, spaces to '-', '-N' for repeats."""
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    anchors, seen = set(), {}
    for heading in re.findall(r"^#+ (.+)$", text, flags=re.M):
        slug = re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
        anchors.add(f"{slug}-{seen[slug]}" if slug in seen else slug)
        seen[slug] = seen.get(slug, 0) + 1
    return anchors


def test_readme_links_resolve():
    anchors = _github_anchors(README)
    for target in re.findall(r"\]\(([^)\s]+)\)", README):
        if target.startswith(("http://", "https://")):
            continue
        path, _, anchor = target.partition("#")
        if path:
            assert (ROOT / path).exists(), f"README links to missing file {path}"
        else:
            assert anchor in anchors, f"README links to missing anchor #{anchor}"


def test_readme_job_names_exist():
    jobs = set()
    for name in REUSABLE:
        jobs |= set(_load_workflow(WORKFLOWS_DIR / name)["jobs"])
    for stale in ("publish-nightly-release", "publish-tagged-release"):
        assert stale not in README
    for first, second in re.findall(r"^\s*- `([\w-]+)(?: / ([\w-]+))?`$", README, flags=re.M):
        for job in filter(None, (first, second)):
            assert job in jobs, f"README names unknown job {job}"


def test_no_invalid_pre_commit_install_option():
    example = (ROOT / "examples" / "pre-commit-config.yaml.example").read_text(encoding="utf-8")
    for doc in (README, AGENTS, example):
        assert not re.search(r"pre-commit install[^\n]*--hook-stage", doc)
    assert "pre-commit install --hook-type pre-push" in example


def test_pre_commit_run_gets_no_extra_args():
    # pre-commit 4.x rejects `pre-commit run <hook> ... -- <args>` ("unrecognized arguments")
    for doc in (README, AGENTS):
        assert not re.search(r"pre-commit run[^\n]* -- ", doc)


def test_readme_image_tags_match_build_workflow():
    # build-container-image.yml tags: <variant>-<sha|ref> and latest / freecad-latest
    tags = set(re.findall(r"ghcr\.io/ebirn/freecad_tools:([\w.<>-]+)", README))
    tags |= set(re.findall(r"`((?:slim|tools|freecad)-[\w.<>-]+)`", README))
    tags |= set(re.findall(r"`((?:slim|tools|freecad)?-?latest)`", README))
    # Same prefix, but not image tags: hook ids, console scripts, the artifact name
    not_tags = {h["id"] for h in yaml.safe_load((ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8"))}
    not_tags |= set(re.findall(r"^([\w-]+) = ", (ROOT / "pyproject.toml").read_text(encoding="utf-8"), flags=re.M))
    not_tags.add("freecad-tools-artifacts")
    tags -= not_tags
    assert tags
    concrete = {t for t in tags if "<" not in t and "X.Y.Z" not in t}  # placeholders
    scheme = r"latest|freecad-latest|(?:tools|freecad)-(?:main|v\d+\.\d+\.\d+|[0-9a-f]{7})"
    bad = sorted(t for t in concrete if not re.fullmatch(scheme, t))
    assert not bad, f"README names image tags the build does not create: {bad}"
    git_tags = _git_tags()
    for tag in concrete:
        version = re.fullmatch(r"(?:tools|freecad)-(v\d+\.\d+\.\d+)", tag)
        if version:
            assert version.group(1) not in TAGS_WITHOUT_IMAGE, f"no image exists for {tag}"
            if git_tags:
                assert version.group(1) in git_tags, f"{tag}: no such git tag"


def test_pre_commit_example_rev_is_a_release_tag():
    config = yaml.safe_load((ROOT / "examples" / "pre-commit-config.yaml.example").read_text(encoding="utf-8"))
    rev = config["repos"][0]["rev"]
    assert re.fullmatch(r"v\d+\.\d+\.\d+", rev), rev
    # v0.5.0 and older do not discover .freecad_tools/config.yml
    assert tuple(int(p) for p in rev[1:].split(".")) >= (0, 6, 0), rev
    git_tags = _git_tags()
    if not git_tags:
        pytest.skip("no git tags in this clone (shallow checkout)")
    assert rev in git_tags, f"rev {rev} is not a git tag"


# --- consumer integration guide (#45) --------------------------------------


def _guide():
    match = re.search(r"^## Consumer Integration Guide\n(.*?)^## ", README, flags=re.S | re.M)
    assert match, "README has no section '## Consumer Integration Guide'"
    return match.group(1)


def _github_slug(heading):
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_guide_files_exist():
    names = re.findall(r"\b(?<!\.git/)((?:examples|tools|hooks|templates|macros)/[\w./-]+)", _guide())
    names += re.findall(r"\]\(([\w./-]+\.\w+)\)", _guide())  # relative links: [text](file)
    assert names
    missing = sorted({n for n in names if not (ROOT / n).exists()})
    assert not missing, f"guide names missing files: {missing}"


def test_guide_export_options_exist():
    help_text = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "export.py"), "--help"], capture_output=True, text=True, check=True
    ).stdout
    options = set(re.findall(r"--[a-z][\w-]*", help_text))
    used = set()
    for line in _guide().splitlines():
        for command in re.findall(r"(?:freecad-export|export\.py)(?![\w-])[^`]*", line):
            used |= set(re.findall(r"(?<!\w)--[a-z][\w-]*", command))
    assert {"--doctor", "--dry-run", "--list-exports"} <= used
    assert not sorted(used - options), f"guide names unknown options: {sorted(used - options)}"


def test_guide_anchors_resolve():
    slugs = {_github_slug(h) for h in re.findall(r"^#+ (.+)$", README, flags=re.M)}
    anchors = set(re.findall(r"\]\(#([\w-]+)\)", _guide()))
    assert anchors
    assert not sorted(anchors - slugs), f"guide links to missing headings: {sorted(anchors - slugs)}"


@pytest.mark.parametrize(
    ("message", "source"),
    [
        ("Config validation passed. Run without --dry-run to perform export.", "fc_export.py"),
        ("Result: OK", "doctor.py"),
    ],
)
def test_guide_expected_output_is_real(message, source):
    assert message in _guide()
    assert message in (ROOT / "tools" / source).read_text(encoding="utf-8")


# --- caller workflows ------------------------------------------------------

INPUT_TYPES = {"boolean": bool, "string": str, "number": (int, float)}
# Fixed values the issue (#63) specifies per caller
CALLER_SPEC = {
    "nightly.yml": {"with": {"is_rolling_release": True}},
    "tag.yml": {"with": {"is_rolling_release": False}},
    "ci.yml": {"with": {"dry_run": True}},
    "diff.yml": {"with": {}},
}


def test_caller_triggers():
    nightly = _load_workflow(CALLERS_DIR / "nightly.yml")["on"]
    assert nightly["schedule"] and "workflow_dispatch" in nightly
    tag = _load_workflow(CALLERS_DIR / "tag.yml")["on"]
    assert tag["push"]["tags"] == ["v*"] and set(tag["push"]) == {"tags"}
    assert tag["workflow_dispatch"]["inputs"]["release_tag"]["type"] == "string"
    tag_with = _load_workflow(CALLERS_DIR / "tag.yml")["jobs"]["publish"]["with"]
    assert tag_with["release_tag"] == "${{ inputs.release_tag }}"
    ci = _load_workflow(CALLERS_DIR / "ci.yml")["on"]
    assert "pull_request" in ci and "push" in ci


def test_caller_examples_exist():
    assert {p.name for p in _caller_files()} == {"nightly.yml", "tag.yml", "ci.yml", "diff.yml"}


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
        for key, value in (job.get("with") or {}).items():
            expected_type = INPUT_TYPES[inputs[key]["type"]]
            assert isinstance(value, expected_type) and not (expected_type is str and isinstance(value, bool)), (
                f"{path.name}: {key}={value!r} is not a {inputs[key]['type']}"
            )
        for key, value in CALLER_SPEC[path.name]["with"].items():
            assert (job.get("with") or {}).get(key) is value, f"{path.name}: {key} must be {value}"
        ref = match.group(2)
        if re.fullmatch(r"v\d+\.\d+\.\d+", ref):
            # A release ref pins the image of the same release (README "Pinning")
            image = (job.get("with") or {}).get("container_image")
            # Versions after v0.9.0 select the image themselves (#95)
            if image is not None or tuple(int(p) for p in ref[1:].split(".")) <= (0, 9, 0):
                assert image == f"ghcr.io/ebirn/freecad_tools:freecad-{ref}", f"{path.name}: container_image {image}"
            assert ref not in TAGS_WITHOUT_IMAGE, f"{path.name}: no image exists for {ref}"
            git_tags = _git_tags()
            assert not git_tags or ref in git_tags, f"{path.name}: {ref} is not a git tag"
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


# --- AGENTS.md guide for consumer repositories (issue #46) ----------------

CONSUMER_HEADING = "## Agents in consumer repositories"


def _consumer_guide():
    """Text of the consumer guide section, up to the next level-2 heading outside a code fence."""
    start = AGENTS.index(CONSUMER_HEADING)
    lines, in_fence = [], False
    for line in AGENTS[start:].splitlines()[1:]:
        if line.startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            break
        lines.append(line)
    return "\n".join(lines)


def _tools_source():
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "tools").glob("*.py")))


def test_consumer_guide_options_exist_in_cli():
    help_text = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "export.py"), "--help"], capture_output=True, text=True, check=True
    ).stdout
    options = set(re.findall(r"(?<![\w-])(--[a-z][\w-]*|-v)\b", _consumer_guide()))
    assert {"--doctor", "--json", "--dry-run", "--list-exports", "--name", "--output-root"} <= options
    missing = sorted(o for o in options if not re.search(rf"(?<![\w-]){re.escape(o)}\b", help_text))
    assert not missing, f"consumer guide names unknown export.py options: {missing}"


def test_consumer_guide_env_vars_are_read_by_tools():
    names = set(re.findall(r"`(FREECAD_[A-Z0-9_]+)`", _consumer_guide()))
    assert {"FREECAD_CMD", "FREECAD_GUI_BINARY", "FREECAD_TOOLS_OUTPUT_ROOT", "FREECAD_TOOLS_LOG_LEVEL"} <= names
    source = _tools_source()
    missing = sorted(n for n in names if f'"{n}"' not in source)
    assert not missing, f"consumer guide names env vars that tools/ does not read: {missing}"


def test_consumer_guide_paths_exist():
    paths = set(re.findall(r"`((?:tools|examples)/[\w./-]+\.\w+)`", _consumer_guide()))
    assert "tools/config.schema.json" in paths
    assert not sorted(p for p in paths if not (ROOT / p).exists())


def test_consumer_guide_config_names_match_code():
    guide = _consumer_guide()
    assert ", ".join(fc_export.get_config_candidates()) in guide.replace(" (legacy)", "").replace("`", "")
    schema = __import__("json").loads((ROOT / "tools" / "config.schema.json").read_text(encoding="utf-8"))
    for key in schema["properties"]:
        assert f"`{key}`" in guide, f"top-level key {key} missing from the consumer guide"


def test_consumer_guide_doctor_json_matches_code(monkeypatch):
    import doctor  # noqa: PLC0415

    guide = _consumer_guide()
    keys = re.search(r"Each entry has the keys ((?:`\w+`(?:, )?)+)\.", guide)
    assert keys, "the guide must name the doctor JSON keys"
    assert re.findall(r"`(\w+)`", keys.group(1)) == list(doctor._check("x", "ok", ""))
    for status in ("ok", "warn", "missing"):
        assert f"`{status}`" in guide
    # every check name the code can report is in the table, and no other
    for name in ("find_freecadcmd", "find_freecad_gui_binary"):
        monkeypatch.setattr(doctor.binary_discovery, name, lambda *a, **k: None)
    monkeypatch.setattr(doctor.binary_discovery, "find_slicer_binary", lambda *a, **k: None)
    reported = {c["name"] for c in doctor.run_checks(None)}
    table = set()
    for row in re.findall(r"^\| (`[a-z0-9_`, ]+`) \|", guide, flags=re.M):
        table |= set(re.findall(r"`(\w+)`", row))
    assert table - {"name"} == reported  # "name" is the header cell


def test_consumer_guide_readme_references_exist():
    headings = set(re.findall(r"^#+ (.+?)\s*$", README, flags=re.M))
    refs = []
    for group in re.findall(r'README\.md ((?:"[^"]+"(?:,| and)?\s*)+)', _consumer_guide()):
        refs += [" ".join(r.split()) for r in re.findall(r'"([^"]+)"', group)]
    assert refs
    missing = sorted(r for r in refs if r not in headings)
    assert not missing, f"consumer guide names README headings that do not exist: {missing}"


def test_consumer_guide_link_anchor_matches_heading():
    anchor = CONSUMER_HEADING[3:].lower().replace(" ", "-")
    assert f"AGENTS.md#{anchor}" in _consumer_guide()
