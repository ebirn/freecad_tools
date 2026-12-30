"""Run the script of cleanup-container-images.yml with a fake gh and curl."""

import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "cleanup-container-images.yml"
BUILD_WORKFLOW = WORKFLOW.parent / "build-container-image.yml"

pytestmark = pytest.mark.skipif(os.name == "nt" or not shutil.which("jq"), reason="needs bash and jq")

# The answers are files: gh names them by the last part of the API path, curl by the digest.
FAKE_GH = """#!/bin/sh
case "$*" in
  *"-X DELETE"*) for last; do :; done; echo "${last##*/}" >> "$FAKE/deleted"; exit 0;;
  *versions*) file=versions;; *branches*) file=branches;; *pulls*) file=pulls;;
  *tags*) file=tags;; *releases*) file=releases;;
esac
[ "$FAKE_FAIL" = "$file" ] && { echo "HTTP 502" >&2; exit 1; }
cat "$FAKE/$file"
"""
FAKE_CURL = """#!/bin/sh
for last; do :; done
case "$last" in
  *token*) echo '{"token": "t"}';;
  *) [ "$FAKE_FAIL" = manifest ] && exit 22; cat "$FAKE/${last##*/}" 2>/dev/null || echo '{}';;
esac
"""


def _version(number, tags=(), days=10):
    updated = datetime.now(timezone.utc) - timedelta(days=days)
    return {
        "id": number,
        "name": f"sha256:{number}",
        "updated_at": updated.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "metadata": {"container": {"tags": list(tags)}},
    }


def _cleanup(tmp_path, versions, fail="", **env):
    """Run the script; returns the result and the ids of the deleted versions."""
    for name, script in (("gh", FAKE_GH), ("curl", FAKE_CURL)):
        (tmp_path / name).write_text(script)
        (tmp_path / name).chmod(0o755)
    (tmp_path / "versions").write_text(json.dumps(versions))
    (tmp_path / "branches").write_text("main\nfix/open\n")
    (tmp_path / "pulls").write_text("")
    (tmp_path / "tags").write_text("v1.0.0\nabc1234\n")
    (tmp_path / "releases").write_text("v1.0.0\n")
    # version 1 is an image index that refers to version 2
    (tmp_path / "sha256:1").write_text(json.dumps({"manifests": [{"digest": "sha256:2"}]}))
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["cleanup-ghcr"]["steps"]
    result = subprocess.run(
        ["bash", "-c", next(s["run"] for s in steps if "run" in s)],
        env={
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "FAKE": str(tmp_path),
            "FAKE_FAIL": fail,
            "OWNER": "owner",
            "REPO": "repo",
            "PACKAGE_NAME": "package",
            "GH_TOKEN": "t",
            "dry_run": "false",
            "max_age_days": "1",
            "extra_keep_tags": "",
            **env,
        },
        capture_output=True,
        text=True,
    )
    deleted = tmp_path / "deleted"
    return result, [int(line) for line in deleted.read_text().split()] if deleted.exists() else []


VERSIONS = [
    _version(1, ["freecad-v1.0.0"]),
    _version(2),  # part of version 1
    _version(3, ["freecad-main", "freecad-latest"]),
    _version(4, ["tools-fix-open"]),  # branch fix/open
    _version(5, ["tools-abc1234"]),  # commit of the tag v1.0.0
    _version(6, ["tools-main-old"]),
    _version(7, ["freecad-gone", "freecad-1111111"]),
    _version(8),
    _version(9, ["freecad-2222222"], days=0),
]


def test_deletes_only_old_versions_that_nothing_uses(tmp_path):
    result, deleted = _cleanup(tmp_path, VERSIONS)

    assert result.returncode == 0, result.stderr
    assert deleted == [6, 7, 8]


def test_dry_run_deletes_nothing(tmp_path):
    result, deleted = _cleanup(tmp_path, VERSIONS, dry_run="true")

    assert result.returncode == 0, result.stderr
    assert result.stdout.count("[dry-run] delete") == 3
    assert deleted == []


@pytest.mark.parametrize("fail", ["branches", "pulls", "tags", "releases", "versions", "manifest"])
def test_failed_request_deletes_nothing(tmp_path, fail):
    """An incomplete keep list would delete images that are in use."""
    result, deleted = _cleanup(tmp_path, VERSIONS, fail=fail)

    assert result.returncode != 0
    assert deleted == []


@pytest.mark.parametrize(
    "extra", ["tools-main-old\\nfreecad-gone", "tools-main-old\nfreecad-gone\n"], ids=["literal", "real"]
)
def test_extra_keep_tags(tmp_path, extra):
    result, deleted = _cleanup(tmp_path, VERSIONS, extra_keep_tags=extra)

    assert result.returncode == 0, result.stderr
    assert deleted == [8]


def test_runs_after_the_image_build():
    """GitHub stops a schedule after 60 days without repository activity."""
    trigger = yaml.safe_load(WORKFLOW.read_text())[True]["workflow_run"]

    assert trigger["workflows"] == [yaml.safe_load(BUILD_WORKFLOW.read_text())["name"]]
    assert trigger["branches"] == ["main"]
