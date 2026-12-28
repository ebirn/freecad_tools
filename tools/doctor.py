"""Read-only environment diagnostics for `freecad-export --doctor`.

Each check is a dict with ``name``, ``status`` (ok/warn/missing), ``detail`` and ``hint``.
Required checks report ``missing`` when they fail; optional ones report ``warn``.
The exit code is non-zero if any check is ``missing``.
"""

import json
import os
import shutil
import subprocess
import sys

import yaml

try:
    import binary_discovery
except ImportError:
    from tools import binary_discovery

MIN_PYTHON = (3, 10)


def _check(name, status, detail, hint=""):
    return {"name": name, "status": status, "detail": detail, "hint": hint}


def _not_found(name, required, hint):
    return _check(name, "missing" if required else "warn", "not found", hint)


def check_python(version_info=None):
    version = tuple(version_info or sys.version_info)[:3]
    text = ".".join(str(v) for v in version)
    if version[:2] >= MIN_PYTHON:
        return _check("python", "ok", text)
    return _check("python", "missing", f"{text} is too old", "Use Python >= 3.10 (e.g. `uv sync`)")


def _freecad_version(path):
    try:
        result = subprocess.run(
            [path, "--version"], capture_output=True, encoding="utf-8", errors="replace", timeout=60, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return "version unknown"
    lines = (result.stdout or "").strip().splitlines()
    return lines[0] if result.returncode == 0 and lines else "version unknown"


def check_freecadcmd():
    path = binary_discovery.find_freecadcmd()
    if not path:
        return _not_found("freecadcmd", True, "Install FreeCAD or set FREECAD_CMD=/path/to/freecadcmd")
    return _check("freecadcmd", "ok", f"{path} ({_freecad_version(path)})")


def check_freecad_gui(required):
    path = binary_discovery.find_freecad_gui_binary()
    if not path:
        hint = "Needed for TechDraw PDF and screenshots: set FREECAD_GUI_BINARY=/path/to/FreeCAD"
        return _not_found("freecad_gui", required, hint)
    return _check("freecad_gui", "ok", path)


def check_lib3mf(required):
    try:
        import lib3mf  # pylint: disable=import-outside-toplevel

        version = ".".join(str(v) for v in lib3mf.get_wrapper().GetLibraryVersion())
    except Exception as exc:  # pylint: disable=broad-exception-caught  # any failure means unusable
        return _check(
            "lib3mf",
            "missing" if required else "warn",
            f"not importable: {exc}",
            "Install project deps in this Python: `uv sync` or `pip install freecad-tools`",
        )
    return _check("lib3mf", "ok", version)


def check_slicer(engine, override=None, required=False):
    name = f"slicer_{engine}"
    path = binary_discovery.find_slicer_binary(engine, binary_override=override)
    # an override is returned as-is, so confirm it really exists
    if path and (not override or os.path.exists(path) or shutil.which(path)):
        return _check(name, "ok", path)
    hint = f"Install the {engine} slicer or set slicer.binary in the config"
    if override:
        return _check(name, "missing" if required else "warn", f"slicer.binary not found: {override}", hint)
    return _not_found(name, required, hint)


def check_config(config_path):
    """Return (check, config dict or None)."""
    if config_path is None:
        return _check(
            "config", "warn", "no config file found", "Create .freecad_tools/config.yml or pass --config"
        ), None
    if not os.path.exists(config_path):
        return _check("config", "missing", f"not found: {config_path}", "Check the --config path"), None
    try:
        with open(config_path, encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return _check("config", "missing", f"parse error in {config_path}: {exc}", "Fix the YAML syntax"), None
    if not isinstance(config, dict) or not isinstance(config.get("export", []), list):
        hint = "Top level must be a mapping with an `export:` list"
        return _check("config", "missing", f"invalid structure in {config_path}", hint), None
    items = [item for item in config.get("export", []) if isinstance(item, dict)]
    for item in items:
        error = _slicer_config_error(item.get("slicer"))
        if error:
            detail = f"invalid export item {item.get('name', '?')!r} in {config_path}: {error}"
            return _check("config", "missing", detail, "Fix the slicer section"), None
    return _check("config", "ok", f"{config_path} ({len(items)} export item(s))"), items


def _slicer_config_error(slicer):
    """Same structural rules as fc_export.validate_slicer_config for the fields doctor relies on."""
    if not slicer:
        return None
    if not isinstance(slicer, dict):
        return "slicer must be a mapping"
    if slicer.get("enabled", False) and slicer.get("engine") not in ("prusa", "orca"):
        return "slicer.engine must be one of: prusa, orca"
    return None


def _slicer_runs(slicer):
    """Mirror fc_export: run after export (run_after_export, default true) and not slicer.dry_run."""
    return bool(slicer.get("run_after_export", True)) and not slicer.get("dry_run", False)


def run_checks(config_path):
    """Run all checks. Optional checks become required when the config needs them."""
    config_check, items = check_config(config_path)
    checks = [check_python(), check_freecadcmd()]
    needs_gui = any(item.get("screenshots") or item.get("techdraw") for item in items or [])
    checks.append(check_freecad_gui(required=needs_gui))
    checks.append(check_lib3mf(required=items is not None))
    if items is None:
        checks += [check_slicer("prusa"), check_slicer("orca")]
    else:
        slicers = {}  # (engine, binary) -> required by any item
        for item in items:
            slicer = item.get("slicer")
            if slicer and slicer.get("enabled", False):
                key = (slicer["engine"], slicer.get("binary"))
                slicers[key] = slicers.get(key, False) or _slicer_runs(slicer)
        checks += [check_slicer(e, override=b, required=req) for (e, b), req in slicers.items()]
    checks.append(config_check)
    return checks


def exit_code(checks):
    return 1 if any(c["status"] == "missing" for c in checks) else 0


def format_report(checks):
    lines = ["freecad-export doctor"]
    for c in checks:
        lines.append(f"  [{c['status']:<7}] {c['name']:<13} {c['detail']}")
        if c["hint"]:
            lines.append(f"  {'':9} {'':13} hint: {c['hint']}")
    failed = [c["name"] for c in checks if c["status"] == "missing"]
    lines.append(f"Result: FAILED ({', '.join(failed)})" if failed else "Result: OK")
    return "\n".join(lines)


def run(config_path, as_json=False):
    """Print the report to stdout and return the exit code."""
    checks = run_checks(config_path)
    print(json.dumps(checks, indent=2) if as_json else format_report(checks))
    return exit_code(checks)
