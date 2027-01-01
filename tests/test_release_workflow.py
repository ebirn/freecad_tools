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
FAKE_DOCKER = Path(__file__).parent / "fake_docker.py"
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
    for name, script in (("gh", FAKE_GH), ("docker", FAKE_DOCKER)):
        tool = bin_dir / name
        tool.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        tool.chmod(0o755)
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

    def publish(self, sha, fail=None, drop=None, **inputs):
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
        if drop:
            extra["FAKE_GH_DROP_UPLOAD"] = drop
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


ARCHIVES = ["demo-artifacts.tar.gz", "demo-artifacts.zip"]
ARCHIVES_V1 = ["demo-artifacts-v1.0.0.tar.gz", "demo-artifacts-v1.0.0.zip"]
EXAMPLE = {"generated_paths": "docs prints", "asset_paths": "prints/*.3mf docs/*.csv docs/*.pdf"}


def _write(root, *paths):
    for path in paths:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(path)


def _notes_assets(repo):
    notes = (repo.checkout / "dist" / "release-notes.md").read_text()
    section = notes.split("## Assets\n", 1)[1].split("\n\n", 1)[0]
    return [line[2:] for line in section.splitlines()]


@pytest.fixture(name="plates")
def _plates(repo):
    """Generated plates and BOMs, as the export artifact download leaves them."""
    _write(
        repo.checkout / "generated",
        "prints/plate_a.3mf",
        "prints/plate b.3mf",
        "docs/bom.csv",
        "docs/bom.pdf",
    )
    return repo


class TestAssetPaths:
    """#58: files selected by asset_paths become separate release assets."""

    def test_without_asset_paths_uploads_archives_and_deletes_nothing(self, repo):
        # Given
        repo.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": ["hand.txt"]}})

        # When
        result = repo.publish(SHA2, is_rolling_release=True)

        # Then
        assert result.returncode == 0, result.stderr
        assert repo.state["releases"]["nightly"]["assets"] == ["hand.txt", *ARCHIVES]
        assert [c for c in repo.calls if c[:2] == ["release", "delete-asset"]] == []
        assert _notes_assets(repo) == ARCHIVES

    def test_example_patterns_attach_each_file(self, plates):
        # Given / When
        result = plates.publish(SHA1, is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert sorted(plates.state["releases"]["nightly"]["assets"]) == sorted(
            [*ARCHIVES, "plate_a.3mf", "plate.b.3mf", "bom.csv", "bom.pdf"]
        )

    def test_name_with_space_gets_github_name(self, plates):
        # Given / When
        result = plates.publish(SHA1, release_tag="v1.0.0", generated_paths="prints", asset_paths="prints/plate*b.3mf")

        # Then
        assert result.returncode == 0, result.stderr
        assert plates.state["releases"]["v1.0.0"]["assets"] == [*ARCHIVES_V1, "plate.b.3mf"]

    def test_patterns_separated_by_newlines_and_committed_files(self, plates):
        # Given
        _write(plates.checkout, "images/photo.png")

        # When
        result = plates.publish(
            SHA1, release_tag="v1.0.0", generated_paths="docs", asset_paths="docs/bom.csv\nimages/*.png\n"
        )

        # Then
        assert result.returncode == 0, result.stderr
        assert plates.state["releases"]["v1.0.0"]["assets"] == [*ARCHIVES_V1, "bom.csv", "photo.png"]

    def test_notes_list_equals_release_assets(self, plates):
        # Given / When
        result = plates.publish(SHA1, is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert sorted(_notes_assets(plates)) == sorted(plates.state["releases"]["nightly"]["assets"])

    def test_pattern_without_match_fails_before_release_changes(self, plates):
        # Given
        before = {"nightly": {"prerelease": True, "assets": ["plate_a.3mf"]}}
        plates.set_state(tags={"nightly": SHA1}, releases=before)

        # When
        result = plates.publish(SHA2, is_rolling_release=True, generated_paths="prints", asset_paths="prints/*.stl")

        # Then
        assert result.returncode != 0
        assert "prints/*.stl" in result.stderr
        assert plates.changing_calls() == []
        assert plates.state == {"tags": {"nightly": SHA1}, "releases": before}

    def test_name_collision_fails_and_lists_both_paths(self, plates):
        # Given
        _write(plates.checkout, "parts/plate_a.3mf")

        # When
        result = plates.publish(
            SHA1, is_rolling_release=True, generated_paths="prints", asset_paths="prints/*.3mf parts/*.3mf"
        )

        # Then
        assert result.returncode != 0
        assert "prints/plate_a.3mf" in result.stderr
        assert "parts/plate_a.3mf" in result.stderr
        assert plates.changing_calls() == []

    def test_collision_after_github_renaming_fails(self, plates):
        # Given: "plate b.3mf" and "plate.b.3mf" are both stored as "plate.b.3mf"
        _write(plates.checkout, "parts/plate.b.3mf")

        # When
        result = plates.publish(
            SHA1, is_rolling_release=True, generated_paths="prints", asset_paths="prints/*.3mf parts/*.3mf"
        )

        # Then
        assert result.returncode != 0
        assert "prints/plate b.3mf" in result.stderr
        assert "parts/plate.b.3mf" in result.stderr
        assert plates.changing_calls() == []

    def test_collision_with_archive_fails(self, plates):
        # Given
        _write(plates.checkout, "extra/demo-artifacts.zip")

        # When
        result = plates.publish(SHA1, is_rolling_release=True, asset_paths="extra/*.zip")

        # Then
        assert result.returncode != 0
        assert "extra/demo-artifacts.zip" in result.stderr
        assert "dist/demo-artifacts.zip" in result.stderr
        assert plates.changing_calls() == []

    def test_same_file_from_two_patterns_is_not_a_collision(self, plates):
        # Given / When
        result = plates.publish(
            SHA1, release_tag="v1.0.0", generated_paths="docs", asset_paths="docs/*.csv docs/bom.csv"
        )

        # Then
        assert result.returncode == 0, result.stderr
        assert plates.state["releases"]["v1.0.0"]["assets"] == [*ARCHIVES_V1, "bom.csv"]


class TestRollingAssetCleanup:
    """#58: a rolling run removes its own stale assets, and only those."""

    def test_second_run_removes_asset_of_removed_file(self, plates):
        # Given
        first = plates.publish(SHA1, is_rolling_release=True, **EXAMPLE)
        assert first.returncode == 0, first.stderr
        (plates.checkout / "generated" / "prints" / "plate b.3mf").unlink()
        shutil.rmtree(plates.checkout / "prints")

        # When
        result = plates.publish(SHA2, is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert "plate.b.3mf" not in plates.state["releases"]["nightly"]["assets"]
        assert sorted(plates.state["releases"]["nightly"]["assets"]) == sorted(_notes_assets(plates))

    def test_cleanup_also_removes_assets_added_by_hand(self, plates):
        # Given
        plates.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": ["hand.txt"]}})

        # When
        result = plates.publish(SHA2, is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert "hand.txt" not in plates.state["releases"]["nightly"]["assets"]

    def test_failed_upload_removes_nothing(self, plates):
        # Given
        before = {"nightly": {"prerelease": True, "assets": ["old_plate.3mf", *ARCHIVES]}}
        plates.set_state(tags={"nightly": SHA1}, releases=before)

        # When
        result = plates.publish(SHA2, fail="release upload", is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode != 0
        assert [c for c in plates.calls if c[:2] == ["release", "delete-asset"]] == []
        assert plates.state["releases"]["nightly"]["assets"] == before["nightly"]["assets"]

    def test_rolling_cleanup_leaves_other_releases_unchanged(self, plates):
        # Given
        older = {"prerelease": False, "assets": ["old_plate.3mf", "demo-artifacts-v0.9.zip"]}
        plates.set_state(
            tags={"v0.9": SHA1, "nightly": SHA1},
            releases={"v0.9": older, "nightly": {"prerelease": True, "assets": ["old_plate.3mf"]}},
        )

        # When
        result = plates.publish(SHA2, is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert plates.state["releases"]["v0.9"] == older
        assert "old_plate.3mf" not in plates.state["releases"]["nightly"]["assets"]
        deletes = [c for c in plates.calls if c[:2] == ["release", "delete-asset"]]
        assert deletes and all(c[c.index("--") + 1] == "nightly" for c in deletes)

    def test_versioned_release_deletes_no_assets(self, plates):
        # Given
        plates.set_state(
            tags={"v1.0.0": SHA1, "nightly": SHA1},
            releases={
                "v1.0.0": {"prerelease": False, "assets": ["old_plate.3mf"]},
                "nightly": {"prerelease": True, "assets": ["old_plate.3mf"]},
            },
        )

        # When
        result = plates.publish(SHA2, release_tag="v1.0.0", **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert [c for c in plates.calls if c[:2] == ["release", "delete-asset"]] == []
        assert "old_plate.3mf" in plates.state["releases"]["v1.0.0"]["assets"]
        assert plates.state["releases"]["nightly"]["assets"] == ["old_plate.3mf"]


def _deletes(repo):
    return [c for c in repo.calls if c[:2] == ["release", "delete-asset"]]


class TestAssetNames:
    """#58 review: asset names that GitHub or gh would treat differently."""

    @pytest.mark.parametrize(
        ("file_name", "asset"),
        [("-x.3mf", "x.3mf"), ("readme.", "readme"), ("plate. b.3mf", "plate.b.3mf")],
    )
    def test_sanitised_name(self, repo, file_name, asset):
        # Given
        _write(repo.checkout, f"prints/{file_name}")

        # When
        result = repo.publish(SHA1, release_tag="v1.0.0", asset_paths="prints/*")

        # Then
        assert result.returncode == 0, result.stderr
        assert repo.state["releases"]["v1.0.0"]["assets"] == [*ARCHIVES_V1, asset]
        assert _notes_assets(repo) == [*ARCHIVES_V1, asset]

    def test_stale_asset_with_leading_dash_is_deleted(self, plates):
        # Given: an asset added by hand, which gh would read as a flag
        plates.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": ["-old.3mf"]}})

        # When
        result = plates.publish(SHA2, is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert "-old.3mf" not in plates.state["releases"]["nightly"]["assets"]

    @pytest.mark.parametrize("file_name", ["!!!", "...", "日本"])
    def test_name_that_sanitises_to_empty_fails(self, plates, file_name):
        # Given
        _write(plates.checkout, f"odd/{file_name}")

        # When
        result = plates.publish(SHA1, is_rolling_release=True, asset_paths=f"odd/{file_name}")

        # Then
        assert result.returncode != 0
        assert f"odd/{file_name}" in result.stderr
        assert plates.changing_calls() == []

    def test_case_only_collision_fails(self, plates):
        # Given
        _write(plates.checkout, "a/Plate.3mf", "b/plate.3mf")

        # When
        result = plates.publish(SHA1, is_rolling_release=True, asset_paths="a/*.3mf b/*.3mf")

        # Then
        assert result.returncode != 0
        assert "a/Plate.3mf" in result.stderr and "b/plate.3mf" in result.stderr
        assert plates.changing_calls() == []

    def test_bundle_name_with_space_uses_stored_archive_names(self, plates):
        # Given
        plates.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": []}})

        # When
        result = plates.publish(SHA2, is_rolling_release=True, bundle_name="my project", **EXAMPLE)

        # Then
        assert result.returncode == 0, result.stderr
        assert "my.project.zip" in _notes_assets(plates)
        assert sorted(_notes_assets(plates)) == sorted(plates.state["releases"]["nightly"]["assets"])

    def test_file_colliding_with_sanitised_archive_name_fails(self, plates):
        # Given
        _write(plates.checkout, "p/my.project.zip")

        # When
        result = plates.publish(SHA1, is_rolling_release=True, bundle_name="my project", asset_paths="p/*.zip")

        # Then
        assert result.returncode != 0
        assert "p/my.project.zip" in result.stderr
        assert plates.changing_calls() == []


class TestAssetPathSafety:
    """#58 review: never publish files from outside the checkout."""

    def test_symlinked_file_fails(self, plates, tmp_path):
        # Given
        secret = tmp_path / "outside.txt"
        secret.write_text("token")
        (plates.checkout / "prints").mkdir()
        (plates.checkout / "prints" / "link.3mf").symlink_to(secret)

        # When
        result = plates.publish(SHA1, is_rolling_release=True, asset_paths="prints/*.3mf")

        # Then
        assert result.returncode != 0
        assert "prints/link.3mf" in result.stderr
        assert plates.changing_calls() == []

    def test_file_in_symlinked_directory_fails(self, plates, tmp_path):
        # Given
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "secret.3mf").write_text("token")
        (plates.checkout / "linked").symlink_to(outside)

        # When
        result = plates.publish(SHA1, is_rolling_release=True, asset_paths="linked/*.3mf")

        # Then
        assert result.returncode != 0
        assert "linked/secret.3mf" in result.stderr
        assert plates.changing_calls() == []

    @pytest.mark.parametrize(
        "pattern", ["/etc/hosts", "../gh-state.json", "prints/../../gh-state.json", "prints/../README.md"]
    )
    def test_absolute_or_parent_pattern_fails(self, plates, pattern):
        # Given / When
        result = plates.publish(SHA1, is_rolling_release=True, generated_paths="prints", asset_paths=pattern)

        # Then
        assert result.returncode != 0
        assert f"must be relative and inside the repository: {pattern}" in result.stderr
        assert plates.changing_calls() == []

    def test_pattern_matching_only_a_directory_fails(self, plates):
        # Given / When
        result = plates.publish(SHA1, is_rolling_release=True, generated_paths="prints", asset_paths="pri*")

        # Then
        assert result.returncode != 0
        assert "pri*" in result.stderr
        assert plates.changing_calls() == []


class TestCleanupGuards:
    """#58 review: the cleanup must not delete when it cannot trust the listing or the input."""

    def test_asset_missing_after_upload_deletes_nothing(self, plates):
        # Given
        plates.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": ["old.3mf"]}})

        # When
        result = plates.publish(SHA2, drop="plate_a.3mf", is_rolling_release=True, **EXAMPLE)

        # Then
        assert result.returncode != 0
        assert "plate_a.3mf" in result.stderr
        assert _deletes(plates) == []
        assert "old.3mf" in plates.state["releases"]["nightly"]["assets"]

    def test_whitespace_only_asset_paths_deletes_nothing(self, repo):
        # Given
        repo.set_state(tags={"nightly": SHA1}, releases={"nightly": {"prerelease": True, "assets": ["hand.txt"]}})

        # When
        result = repo.publish(SHA2, is_rolling_release=True, asset_paths=" \n  ")

        # Then
        assert result.returncode == 0, result.stderr
        assert _deletes(repo) == []
        assert "hand.txt" in repo.state["releases"]["nightly"]["assets"]


# --- release.yml: the GitHub release of freecad_tools itself ---------------

SELF_RELEASE = Path(__file__).parent.parent / ".github" / "workflows" / "release.yml"


def _self_release(tmp_path, releases, event="push", release_tag="", extra=None):
    """Run the `run:` step of the github-release job against the fake gh, with dist/ already downloaded."""
    job = yaml.safe_load(SELF_RELEASE.read_text())["jobs"]["github-release"]
    step = next(s for s in job["steps"] if "run" in s)
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "freecad_tools-1.0.0.tar.gz").write_text("sdist")
    (tmp_path / "gh-state.json").write_text(json.dumps({"tags": {}, "releases": releases}))
    (tmp_path / "gh-calls.log").write_text("")
    ref = "main" if event == "workflow_dispatch" else "v1.0.0"
    env = _base_env(tmp_path, {"GITHUB_REF_NAME": ref, "GITHUB_EVENT_NAME": event, **(extra or {})})
    env.update({k: _expand(v, {"release_tag": release_tag}) for k, v in step.get("env", {}).items()})
    result = _run_script(step["run"], tmp_path, env)
    state = json.loads((tmp_path / "gh-state.json").read_text())
    return result, state["releases"]["v1.0.0"]


class TestSelfRelease:
    def test_new_release_gets_generated_notes(self, tmp_path):
        result, release = _self_release(tmp_path, {})

        assert result.returncode == 0, result.stderr
        assert release["body"].startswith("# Release v1.0.0")
        assert sorted(release["assets"]) == ["freecad_tools-1.0.0.tar.gz", "pypi-checksums.sha256"]

    def test_existing_notes_are_kept(self, tmp_path):
        hand_written = {"prerelease": False, "assets": [], "body": "Hand-written notes"}

        result, release = _self_release(tmp_path, {"v1.0.0": hand_written})

        assert result.returncode == 0, result.stderr
        assert release["body"] == "Hand-written notes"
        assert "pypi-checksums.sha256" in release["assets"]

    def test_empty_notes_are_replaced(self, tmp_path):
        result, release = _self_release(tmp_path, {"v1.0.0": {"prerelease": False, "assets": [], "body": ""}})

        assert result.returncode == 0, result.stderr
        assert release["body"].startswith("# Release v1.0.0")

    def test_manual_run_takes_the_tag_from_the_input(self, tmp_path):
        result, release = _self_release(tmp_path, {}, event="workflow_dispatch", release_tag="v1.0.0")

        assert result.returncode == 0, result.stderr
        assert release["body"].startswith("# Release v1.0.0")

    def test_new_immutable_release_gets_its_assets(self, tmp_path):
        """An immutable release refuses assets after it is published, so they go in with the create call."""
        result, release = _self_release(tmp_path, {}, extra={"FAKE_GH_IMMUTABLE": "1"})

        assert result.returncode == 0, result.stderr
        assert sorted(release["assets"]) == ["freecad_tools-1.0.0.tar.gz", "pypi-checksums.sha256"]

    def test_rerun_on_a_complete_immutable_release_passes(self, tmp_path):
        assets = ["freecad_tools-1.0.0.tar.gz", "pypi-checksums.sha256"]
        published = {"prerelease": False, "assets": assets, "body": "Hand-written notes", "immutable": True}

        result, release = _self_release(tmp_path, {"v1.0.0": published})

        assert result.returncode == 0, result.stderr
        assert release["assets"] == assets
        assert release["body"] == "Hand-written notes"

    def test_immutable_release_without_the_assets_fails(self, tmp_path):
        published = {"prerelease": False, "assets": [], "body": "Hand-written notes", "immutable": True}

        result, _ = _self_release(tmp_path, {"v1.0.0": published})

        assert result.returncode != 0


# --- reusable-build-3mf-artifacts.yml: image from the workflow reference (#95)

BUILD_WORKFLOW = WORKFLOW.parent / "reusable-build-3mf-artifacts.yml"
TOOLS_IMAGE = "ghcr.io/ebirn/freecad_tools"
SHA = "f7614ed64822f7366839721d3c6e2e133fcfb85d"


DIFF_WORKFLOW = WORKFLOW.parent / "reusable-diff-freecad.yml"


def _pull_image(tmp_path, ref, container_image="", images=(), workflow=BUILD_WORKFLOW):
    """Run the pull step; returns the result and the image that the next steps use."""
    (job,) = yaml.safe_load(workflow.read_text())["jobs"].values()
    steps = job["steps"]
    step = next(s for s in steps if s.get("name") == "Pull container image")
    assert step["env"].pop("WORKFLOW_REF") in (
        "${{ inputs.workflow_ref || job.workflow_ref }}",
        "${{ job.workflow_ref }}",
    )
    (tmp_path / "gh-state.json").write_text(json.dumps({"images": dict.fromkeys(images, "sha256:x")}))
    github_env = tmp_path / "github-env"
    github_env.write_text("")
    env = _base_env(tmp_path, {"GITHUB_ENV": str(github_env)})
    env.update({k: _expand(v, {"container_image": container_image}) for k, v in step["env"].items()})
    env["WORKFLOW_REF"] = f"ebirn/freecad_tools/.github/workflows/reusable-build-3mf-artifacts.yml@{ref}" if ref else ""
    result = _run_script(step["run"], tmp_path, env)
    return result, github_env.read_text().strip().partition("=")[2]


class TestImageSelection:
    @pytest.mark.parametrize(
        ("ref", "tag"),
        [
            ("refs/tags/v0.10.0", "freecad-v0.10.0"),
            (SHA, "freecad-f7614ed"),
            ("refs/heads/main", "freecad-latest"),
            ("refs/heads/feature/x", "freecad-latest"),
        ],
    )
    def test_image_follows_the_workflow_ref(self, tmp_path, ref, tag):
        result, image = _pull_image(tmp_path, ref, images=[f"{TOOLS_IMAGE}:{tag}"])

        assert result.returncode == 0, result.stderr
        assert image == f"{TOOLS_IMAGE}:{tag}"

    @pytest.mark.parametrize(
        ("ref", "tag"),
        [("refs/tags/v0.11.0", "tools-v0.11.0"), (SHA, "tools-f7614ed"), ("refs/heads/main", "latest")],
    )
    def test_diff_uses_the_slim_image(self, tmp_path, ref, tag):
        result, image = _pull_image(tmp_path, ref, images=[f"{TOOLS_IMAGE}:{tag}"], workflow=DIFF_WORKFLOW)

        assert result.returncode == 0, result.stderr
        assert image == f"{TOOLS_IMAGE}:{tag}"

    def test_explicit_image_wins(self, tmp_path):
        result, image = _pull_image(tmp_path, "refs/tags/v0.10.0", "example.org/own:1", images=["example.org/own:1"])

        assert result.returncode == 0, result.stderr
        assert image == "example.org/own:1"

    def test_missing_image_fails_and_names_image_and_ref(self, tmp_path):
        result, image = _pull_image(tmp_path, "refs/tags/v0.10.0", images=[f"{TOOLS_IMAGE}:freecad-latest"])

        assert result.returncode != 0
        assert f"{TOOLS_IMAGE}:freecad-v0.10.0" in result.stderr
        assert "refs/tags/v0.10.0" in result.stderr
        assert image == ""

    @pytest.mark.parametrize("ref", ["", "refs/pull/1/merge"])
    def test_unknown_ref_fails(self, tmp_path, ref):
        result, _ = _pull_image(tmp_path, ref, images=[f"{TOOLS_IMAGE}:freecad-latest"])

        assert result.returncode != 0
        assert "Set the input container_image" in result.stderr

    @pytest.mark.parametrize("path", [BUILD_WORKFLOW, WORKFLOW], ids=lambda p: p.name)
    def test_container_image_is_empty_by_default(self, path):
        triggers = yaml.safe_load(path.read_text())[True]

        for trigger in triggers.values():
            assert trigger["inputs"]["container_image"]["default"] == ""

    def test_publish_workflow_passes_the_input_on(self):
        call = _workflow()["jobs"]["validate-export-config"]

        assert call["with"]["container_image"] == "${{ inputs.container_image }}"

    def test_publish_workflow_passes_its_own_ref_on(self):
        """In a nested call, job.workflow_ref holds a commit, also if the caller used a branch or a tag."""
        jobs = _workflow()["jobs"]
        first, call = jobs["validate-release-readiness"], jobs["validate-export-config"]

        assert first["outputs"]["workflow_ref"] == "${{ job.workflow_ref }}"
        assert call["needs"] == "validate-release-readiness"
        assert call["with"]["workflow_ref"] == "${{ needs.validate-release-readiness.outputs.workflow_ref }}"


# --- reusable-diff-freecad.yml: pull request comment ------------------------

COMMENTS = "repos/owner/repo/issues/7/comments"
CHANGES = "## FreeCAD changes\n\n### `Quad.FCStd`\n"


def _write_comment(tmp_path, markdown, existing="", fail=""):
    """Run the comment step with a gh that logs its calls; `fail` names the method that is refused."""
    (job,) = yaml.safe_load(DIFF_WORKFLOW.read_text())["jobs"].values()
    step = next(s for s in job["steps"] if s.get("name") == "Write pull request comment")
    env = _base_env(tmp_path, {"RUNNER_TEMP": str(tmp_path), "NUMBER": "7"})
    log = tmp_path / "calls"
    (tmp_path / "fake-bin" / "gh").write_text(
        f'#!/bin/bash\necho "$*" >> "{log}"\nmethod=GET\n[[ "$*" =~ --method\\ ([A-Z]+) ]] && method="${{BASH_REMATCH[1]}}"\n'
        f'[[ "$method" == "{fail}" ]] && exit 1\n[[ "$method" == GET ]] && printf "%s" "{existing}"\nexit 0\n'
    )
    (tmp_path / "freecad-diff.md").write_text(markdown)
    result = _run_script(step["run"], tmp_path, env)
    assert result.returncode == 0, result.stderr
    return result.stdout, log.read_text()


class TestDiffComment:
    def test_first_comment_is_created(self, tmp_path):
        _, calls = _write_comment(tmp_path, CHANGES)

        assert f"--method POST {COMMENTS} -F body=@" in calls
        assert (tmp_path / "freecad-diff-comment.md").read_text() == "<!-- freecad-diff -->\n" + CHANGES

    @pytest.mark.parametrize("markdown", [CHANGES, "No `.FCStd` file changed.\n"])
    def test_existing_comment_is_updated(self, tmp_path, markdown):
        _, calls = _write_comment(tmp_path, markdown, existing="11\n12\n")

        assert "--method PATCH repos/owner/repo/issues/comments/11 -F body=@" in calls
        assert "POST" not in calls

    def test_no_comment_without_a_changed_file(self, tmp_path):
        _, calls = _write_comment(tmp_path, "No `.FCStd` file changed.\n")

        assert "--method" not in calls

    @pytest.mark.parametrize("fail", ["GET", "POST"])
    def test_read_only_token_gives_a_warning(self, tmp_path, fail):
        output, _ = _write_comment(tmp_path, CHANGES, fail=fail)

        assert "::warning::" in output and "pull-requests: write" in output


# --- reusable-diff-freecad.yml: pictures ------------------------------------

HEAD = "0123456789abcdef"


def _diff_step(name, tmp_path, inputs=None, **env):
    (job,) = yaml.safe_load(DIFF_WORKFLOW.read_text())["jobs"].values()
    step = next(s for s in job["steps"] if s.get("name") == name)
    base = {
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_SERVER_URL": f"file://{tmp_path}",
        "GITHUB_WORKSPACE": str(tmp_path),
        "HEAD_SHA": HEAD,
        "HEAD_REPOSITORY": "owner/repo",
        "NUMBER": "7",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    full = _base_env(tmp_path, {k: _expand(v, inputs or {}) for k, v in step["env"].items()} | base | env)
    (tmp_path / "fake-bin" / "docker").write_text(
        f'#!/bin/bash\nprintf "%s\\n" "$*" >> "{tmp_path}/docker"\n'
        '[[ "$1" == "${DOCKER_FAIL:-}" ]] && exit 1\n[[ "$1" == run ]] && echo "### with pictures"\nexit 0\n'
    )
    result = _run_script(step["run"], tmp_path, full)
    assert result.returncode == 0, result.stderr
    log = tmp_path / "docker"
    return result.stdout, log.read_text() if log.exists() else ""


class TestDrawStep:
    INPUTS = {"image_colors": ""}

    @pytest.mark.parametrize(
        ("image", "expected"),
        [
            (f"{TOOLS_IMAGE}:latest", f"{TOOLS_IMAGE}:freecad-latest"),
            (f"{TOOLS_IMAGE}:tools-v0.12.0", f"{TOOLS_IMAGE}:freecad-v0.12.0"),
            ("example.org/own:1", "example.org/own:1"),
        ],
    )
    def test_uses_the_image_with_freecad(self, tmp_path, image, expected):
        (tmp_path / "freecad-diff.md").write_text(CHANGES)
        _, docker = _diff_step("Draw the changed bodies", tmp_path, self.INPUTS, DIFF_IMAGE=image)

        pull, run = docker.splitlines()
        assert pull == f"pull --quiet {expected}"
        assert "--network none" in run and "/project:ro" in run and "TOKEN" not in run
        assert f"--image-url file://{tmp_path}/owner/repo/raw/diff-images/pr-7/0123456" in run
        assert "--colors" not in run
        assert (tmp_path / "with-images.md").read_text() == "### with pictures\n"

    def test_passes_the_colors_on(self, tmp_path):
        (tmp_path / "freecad-diff.md").write_text(CHANGES)
        _, docker = _diff_step(
            "Draw the changed bodies", tmp_path, {"image_colors": "blue,orange"}, DIFF_IMAGE=f"{TOOLS_IMAGE}:latest"
        )

        assert docker.rstrip().endswith("--colors blue,orange")

    @pytest.mark.parametrize(
        ("markdown", "repository"), [("No `.FCStd` file changed.\n", "owner/repo"), (CHANGES, "someone/fork")]
    )
    def test_nothing_to_do(self, tmp_path, markdown, repository):
        (tmp_path / "freecad-diff.md").write_text(markdown)
        _, docker = _diff_step("Draw the changed bodies", tmp_path, self.INPUTS, HEAD_REPOSITORY=repository)

        assert docker == ""

    @pytest.mark.parametrize("command", ["pull", "run"])
    def test_failure_is_only_a_warning(self, tmp_path, command):
        (tmp_path / "freecad-diff.md").write_text(CHANGES)
        output, _ = _diff_step(
            "Draw the changed bodies", tmp_path, self.INPUTS, DIFF_IMAGE=f"{TOOLS_IMAGE}:latest", DOCKER_FAIL=command
        )

        assert "::warning::No pictures" in output
        assert (tmp_path / "freecad-diff.md").read_text() == CHANGES


class TestStoreStep:
    @pytest.fixture
    def remote(self, tmp_path, monkeypatch):
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            monkeypatch.delenv(name, raising=False)
        path = tmp_path / "owner" / "repo.git"
        subprocess.run(["git", "init", "--quiet", "--bare", str(path)], check=True)
        return path

    def _store(self, tmp_path, names=("Quad.png",), **env):
        (tmp_path / "freecad-diff.md").write_text(CHANGES)
        (tmp_path / "with-images.md").write_text("### with pictures\n")
        folder = tmp_path / "freecad-diff-images"
        shutil.rmtree(folder, ignore_errors=True)
        shutil.rmtree(tmp_path / "freecad-diff-branch", ignore_errors=True)
        folder.mkdir()
        for name in names:
            (folder / name).write_bytes(name.encode())
        output, _ = _diff_step("Store the pictures", tmp_path, **env)
        return output, (tmp_path / "freecad-diff.md").read_text()

    def _git(self, remote, *args):
        return subprocess.run(["git", *args], cwd=remote, check=True, capture_output=True, text=True).stdout

    def test_keeps_only_the_newest_pictures_of_each_pull_request(self, tmp_path, remote):
        for number, head, names in (
            ("7", HEAD, ("Quad.png", "Lid.png")),
            ("8", HEAD, ("Quad.png",)),
            ("7", "fedcba9876", ("Quad.png",)),
        ):
            output, markdown = self._store(tmp_path, names, NUMBER=number, HEAD_SHA=head)
            assert output == "" and markdown == "### with pictures\n"

        files = self._git(remote, "ls-tree", "-r", "--name-only", "diff-images").split()
        assert files == ["pr-7/fedcba9/Quad.png", "pr-8/0123456/Quad.png"]
        assert self._git(remote, "rev-list", "--count", "diff-images").strip() == "1"
        assert self._git(remote, "show", "diff-images:pr-7/fedcba9/Quad.png") == "Quad.png"

    def test_read_only_token_gives_a_warning(self, tmp_path, remote):
        hook = remote / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        (tmp_path / "fake-bin").mkdir()
        (tmp_path / "fake-bin" / "sleep").write_text("#!/bin/sh\n")
        (tmp_path / "fake-bin" / "sleep").chmod(0o755)
        output, markdown = self._store(tmp_path)

        assert "contents: write" in output and markdown == CHANGES

    def test_notes_without_a_picture(self, tmp_path, remote):
        _, markdown = self._store(tmp_path, names=())

        assert markdown == "### with pictures\n"
        assert self._git(remote, "branch") == ""
