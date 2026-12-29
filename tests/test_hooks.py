"""The pre-commit hooks of consumer repositories (hooks/) check the config like the CLI."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def _run_hook(hook, project, config, *args):
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    (project / ".freecad_tools").mkdir()
    (project / ".freecad_tools" / "config.yml").write_text(config, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FREECAD_", "GIT_"))}
    # The hooks run with the python3 on PATH.
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [str(ROOT / "hooks" / hook), *args], cwd=project, env=env, capture_output=True, text=True, timeout=120
    )


@pytest.mark.parametrize("hook", ["freecad-export", "freecad-export-manual"])
def test_hook_rejects_unknown_config_key(hook, tmp_path):
    config = "export:\n  - name: a\n    source: a.FCStd\n    bodies: [Body]\n    plat: {size: [5, 5]}\n"
    result = _run_hook(hook, tmp_path, config, "--list-exports")
    assert result.returncode == 1, result.stderr
    assert "export[0].plat: unknown key" in result.stderr
