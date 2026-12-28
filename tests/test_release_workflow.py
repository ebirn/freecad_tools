#!/usr/bin/env python3
"""Tests for the shell steps of the reusable release workflow.

The steps run as bash scripts with their `env:` filled in from the inputs, and a fake `gh`
(tests/fake_gh.py) on PATH that records its calls and keeps the release state.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "reusable-publish-release.yml"
FAKE_GH = Path(__file__).parent / "fake_gh.py"
STEP_NAME = "Validate bundle paths and generate checksums"
SHA1 = "1111111111111111111111111111111111111111"
SHA2 = "2222222222222222222222222222222222222222"

pytestmark = pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("bash", "sha256sum", "tar", "zip")),
    reason="needs bash, sha256sum, tar and zip",
)


def _workflow():
    # PyYAML reads the `on:` key as True
    return yaml.safe_load(WORKFLOW.read_text())


def _inputs(**overrides):
    defaults = {name: spec.get("default") for name, spec in _workflow()[True]["workflow_call"]["inputs"].items()}
    unknown = set(overrides) - set(defaults)
    assert not unknown, f"not workflow inputs: {unknown}"
    return {**defaults, **overrides}


def _expand(value, inputs):
    """Fill in `${{ inputs.x }}` like GitHub does; other expressions become empty."""

    def render(match):
        expr = match.group(1).strip()
        if expr.startswith("inputs."):
            value = inputs[expr[len("inputs.") :]]
            return str(value).lower() if isinstance(value, bool) else str(value)
        return ""

    return re.sub(r"\$\{\{(.*?)\}\}", render, str(value))


def _run_script(script, cwd, env):
    return subprocess.run(["bash", "-c", script], cwd=cwd, capture_output=True, text=True, check=False, env=env)


def _base_env(tmp_dir, extra=None):
    bin_dir = tmp_dir / "fake-bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_GH}" "$@"\n')
    gh.chmod(0o755)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(tmp_dir),
        "FAKE_GH_STATE": str(tmp_dir / "gh-state.json"),
        "FAKE_GH_LOG": str(tmp_dir / "gh-calls.log"),
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_RUN_ID": "42",
        "GITHUB_REF_TYPE": "branch",
        "GITHUB_REF_NAME": "main",
    }
    env.update(extra or {})
    return env


def _run_step(project_dir, bundle_paths):
    """Run the checksum step of the readiness job."""
    job = _workflow()["jobs"]["validate-release-readiness"]
    step = next(s for s in job["steps"] if s.get("name") == STEP_NAME)
    inputs = _inputs(bundle_paths=bundle_paths)
    env = _base_env(project_dir)
    env.update({k: _expand(v, inputs) for k, v in step.get("env", {}).items()})
    return _run_script(step["run"], project_dir, env)


class FakeRepo:
    """A consumer checkout plus the fake GitHub state that the publish job changes."""

    def __init__(self, root):
        self.root = root
        self.state_file = root / "gh-state.json"
        self.log_file = root / "gh-calls.log"
        self.checkout = root / "checkout"
        self.checkout.mkdir()
        self.state_file.write_text(json.dumps({"tags": {}, "releases": {}}))
        self.log_file.write_text("")

    @property
    def state(self):
        return json.loads(self.state_file.read_text())

    def set_state(self, tags=None, releases=None):
        self.state_file.write_text(json.dumps({"tags": tags or {}, "releases": releases or {}}))

    @property
    def calls(self):
        return [json.loads(line) for line in self.log_file.read_text().splitlines()]

    def changing_calls(self):
        reads = (["release", "view"], ["run", "download"])
        return [c for c in self.calls if c[:2] not in reads and not (c[0] == "api" and "-X" not in c)]

    def publish(self, sha, fail=None, **inputs):
        """Run the `run:` steps of the publish job in order, like a runner, until one fails."""
        values = _inputs(**{"bundle_paths": "README.md", "generated_paths": "", **inputs})
        job = _workflow()["jobs"]["publish-release"]
        github_env = self.root / "github-env"
        github_env.write_text("")
        dist = self.checkout / "dist"
        if dist.exists():
            shutil.rmtree(dist)
        dist.mkdir()
        (dist / "checksums.sha256").write_text("abc  README.md\n")
        extra = {"GITHUB_SHA": sha, "GITHUB_ENV": str(github_env)}
        if fail:
            extra["FAKE_GH_FAIL"] = fail
        result = None
        for step in job["steps"]:
            if "run" not in step:
                continue
            env = _base_env(self.root, extra)
            env.update({k: _expand(v, values) for k, v in {**job.get("env", {}), **step.get("env", {})}.items()})
            env.update(line.split("=", 1) for line in github_env.read_text().splitlines() if "=" in line)
            result = _run_script(step["run"], self.checkout, env)
            if result.returncode != 0:
                return result
        return result


@pytest.fixture(name="repo")
def _repo(tmp_path):
    fake = FakeRepo(tmp_path)
    (fake.checkout / "README.md").write_text("readme\n")
    return fake


@pytest.fixture(name="project_dir")
def _project_dir(tmp_path):
    (tmp_path / "README.md").write_text("readme\n")
    (tmp_path / "notebooks" / "data").mkdir(parents=True)
    (tmp_path / "notebooks" / "calc.ipynb").write_text("{}\n")
    (tmp_path / "notebooks" / "data" / "log.csv").write_text("a,b\n")
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "plot.png").write_bytes(b"\x89PNG")
    return tmp_path


class TestChecksumStep:
    """The checksum step has to cope with the bundle paths a project lists."""

    def test_checksums_plain_files(self, project_dir):
        # Given / When
        result = _run_step(project_dir, "README.md")

        # Then
        assert result.returncode == 0, result.stderr
        assert (project_dir / "dist" / "checksums.sha256").read_text().endswith("  README.md\n")

    def test_checksums_files_inside_directories(self, project_dir):
        # Given / When
        result = _run_step(project_dir, "README.md notebooks img")

        # Then
        assert result.returncode == 0, result.stderr
        lines = (project_dir / "dist" / "checksums.sha256").read_text().splitlines()
        assert [line.split("  ", 1)[1] for line in lines] == [
            "README.md",
            "img/plot.png",
            "notebooks/calc.ipynb",
            "notebooks/data/log.csv",
        ]

    def test_checksum_file_verifies(self, project_dir):
        # Given
        step = _run_step(project_dir, "README.md notebooks img")
        assert step.returncode == 0, step.stderr

        # When
        result = subprocess.run(
            ["sha256sum", "-c", "dist/checksums.sha256"], cwd=project_dir, capture_output=True, text=True, check=False
        )

        # Then
        assert result.returncode == 0, result.stdout + result.stderr

    def test_missing_bundle_path_fails(self, project_dir):
        # Given / When
        result = _run_step(project_dir, "README.md nope")

        # Then
        assert result.returncode != 0
        assert "Missing required bundle path: nope" in result.stderr


class TestWorkflowInputsReachShellThroughEnv:
    """A file pattern or tag name must never become shell code."""

    def test_no_expression_inside_run_scripts(self):
        # Given / When
        scripts = [s["run"] for job in _workflow()["jobs"].values() for s in job.get("steps", []) if "run" in s]

        # Then
        assert scripts
        assert [s for s in scripts if "${{" in s] == []


class TestRollingRelease:
    """#61: the nightly tag follows the built commit and the release is a prerelease."""

    def test_new_rolling_release_is_prerelease_at_built_commit(self, repo):
        # Given / When
        result = repo.publish(SHA1, is_rolling_release=True)

        # Then
        assert result.returncode == 0, result.stderr
        assert repo.state["tags"]["nightly"] == SHA1
        assert repo.state["releases"]["nightly"]["prerelease"] is True

    def test_second_run_moves_nightly_to_second_commit(self, repo):
        # Given
        first = repo.publish(SHA1, is_rolling_release=True)
        assert first.returncode == 0, first.stderr

        # When
        result = repo.publish(SHA2, is_rolling_release=True)

        # Then
        assert result.returncode == 0, result.stderr
        assert repo.state["tags"]["nightly"] == SHA2

    def test_existing_normal_release_becomes_prerelease(self, repo):
        # Given: an older workflow version created nightly as a normal release
        repo.set_state(
            tags={"nightly": SHA1}, releases={"nightly": {"prerelease": False, "assets": ["demo-artifacts.zip"]}}
        )

        # When
        result = repo.publish(SHA2, is_rolling_release=True)

        # Then
        assert result.returncode == 0, result.stderr
        assert repo.state["tags"]["nightly"] == SHA2
        assert repo.state["releases"]["nightly"]["prerelease"] is True

    def test_refused_tag_move_fails_with_actionable_message(self, repo):
        # Given
        repo.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": []}})

        # When
        result = repo.publish(SHA2, fail="api -X PATCH", is_rolling_release=True)

        # Then
        assert result.returncode != 0
        assert "GitHub rejected moving tag 'nightly'" in result.stderr
        assert "fake gh: api -X PATCH failed" in result.stderr
        assert "Possible causes" in result.stderr
        assert "gh release delete nightly --cleanup-tag" in result.stderr
        assert [c for c in repo.changing_calls() if c[:2] == ["release", "edit"]] == []

    def test_failed_tag_lookup_fails_instead_of_treating_tag_as_absent(self, repo):
        # Given: the tag exists, but the API lookup fails with an error that is not 404
        repo.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": []}})

        # When
        result = repo.publish(SHA2, fail="api repos/", is_rolling_release=True)

        # Then
        assert result.returncode != 0
        assert "fake gh: api repos/ failed" in result.stderr
        assert repo.state["tags"]["nightly"] == SHA1
        assert repo.changing_calls() == []

    def test_absent_tag_404_creates_release_at_built_commit(self, repo):
        # Given: an old release whose tag was deleted, so the lookup answers HTTP 404
        repo.set_state(releases={"nightly": {"prerelease": False, "assets": []}})

        # When
        result = repo.publish(SHA2, is_rolling_release=True)

        # Then
        assert result.returncode == 0, result.stderr
        assert [c for c in repo.calls if c[:2] == ["release", "edit"]][0][-2:] == ["--target", SHA2]

    def test_concurrency_group_per_repository_and_release(self):
        # Given / When
        job = _workflow()["jobs"]["publish-release"]

        # Then
        assert job["concurrency"]["cancel-in-progress"] is False
        group = job["concurrency"]["group"]
        for part in (
            "github.repository",
            "inputs.is_rolling_release",
            "'nightly'",
            "inputs.release_tag",
            "github.ref_name",
        ):
            assert part in group


class TestNewlineInputs:
    """#61: a newline in an input must not add lines to $GITHUB_ENV."""

    @pytest.mark.parametrize("field", ["bundle_name", "release_tag"])
    def test_newline_in_input_fails_before_release_changes(self, repo, field):
        # Given
        repo.set_state(tags={"v1.0.0": SHA1})
        inputs = {"release_tag": "v1.0.0", field: "demo\nIS_ROLLING=true\nX="}

        # When
        result = repo.publish(SHA2, **inputs)

        # Then
        assert result.returncode != 0
        assert f"{field} must not contain a newline" in result.stderr
        assert repo.state["tags"]["v1.0.0"] == SHA1
        assert repo.changing_calls() == []


class TestVersionedRelease:
    """#61: versioned releases keep their behaviour."""

    def test_versioned_release_is_not_prerelease_and_tag_stays(self, repo):
        # Given
        repo.set_state(tags={"v1.0.0": SHA1})

        # When
        result = repo.publish(SHA2, release_tag="v1.0.0")

        # Then
        assert result.returncode == 0, result.stderr
        assert repo.state["tags"]["v1.0.0"] == SHA1
        assert repo.state["releases"]["v1.0.0"]["prerelease"] is False
        assert [c for c in repo.calls if c[0] == "api"] == []
        assert not any("--prerelease" in c or "--target" in c for c in repo.calls)


class TestDryRun:
    """#61: a dry run validates and publishes nothing."""

    def test_publish_job_skipped_in_dry_run(self):
        # Given / When
        job = _workflow()["jobs"]["publish-release"]

        # Then
        assert job["if"] == "${{ inputs.dry_run != true }}"

    def test_dry_run_still_validates_bundle_and_export_config(self):
        # Given / When
        jobs = _workflow()["jobs"]

        # Then
        assert "if" not in jobs["validate-release-readiness"]
        assert "if" not in jobs["validate-export-config"]
        assert jobs["validate-export-config"]["with"]["dry_run"] == "${{ inputs.dry_run }}"
