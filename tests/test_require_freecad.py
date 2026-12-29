"""FREECAD_TOOLS_REQUIRE_FREECAD=1 makes the integration tests fail instead of skip without FreeCAD (#87)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(("required", "ok"), [("", True), ("1", False)])
def test_integration_tests_without_freecad(required, ok):
    """The child pytest runs outside freecadcmd, so conftest.py mocks FreeCAD and no real one is found."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_fc_export_integration.py", "-k", "test_resolve_by_name_real"],
        cwd=ROOT,
        env={**os.environ, "FREECAD_TOOLS_REQUIRE_FREECAD": required},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert (result.returncode == 0) == ok, result.stdout
    assert ("1 skipped" in result.stdout) == ok, result.stdout
    assert ("FREECAD_TOOLS_REQUIRE_FREECAD=1, but FreeCAD is not available" in result.stdout) != ok, result.stdout
