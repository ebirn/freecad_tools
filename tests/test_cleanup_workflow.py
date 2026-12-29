"""Test the list of image tags that cleanup-container-images.yml keeps."""

import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "cleanup-container-images.yml"


@pytest.mark.parametrize("extra", ["tools-main\\nfreecad-main", "tools-main\nfreecad-main\n"], ids=["literal", "real"])
def test_extra_keep_tags_are_split_at_newlines_only(tmp_path, extra):
    """`tr '\\\\n' '\\n'` also replaced each letter n, so tools-main did not protect its image."""
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["cleanup-ghcr"]["steps"]
    script = next(s["run"] for s in steps if "extra_keep_tags" in s.get("run", ""))
    start = script.index("printf '%s\\n' \"tools-latest\"")
    part = script[start : script.index("# Keep branch-derived tags")]
    keep = tmp_path / "keep"

    subprocess.run(
        ["bash", "-c", f"set -euo pipefail\n{part}"],
        env={"PATH": "/usr/bin:/bin", "extra_keep_tags": extra, "keep_tags_file": str(keep)},
        check=True,
    )

    assert keep.read_text().split("\n")[3:] == ["tools-main", "freecad-main", ""]
