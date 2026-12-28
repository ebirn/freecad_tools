"""Discovery of external binaries: freecadcmd, the FreeCAD GUI binary, and slicers.

Stdlib only: imported by fc_export.py (venv and FreeCAD's bundled Python) and export.py (--doctor).
Every function takes an optional ``env`` mapping (default ``os.environ``) so it can be unit-tested
without real installs. Windows install locations are only searched when ``os.name == "nt"``.

Precedence (first match wins):
- freecadcmd:  $FREECAD_CMD > FREECADCMD_PATHS (or Windows installs) > ``freecadcmd`` on PATH
- GUI binary:  $FREECAD_GUI_BINARY > FREECAD_GUI_PATHS (or Windows installs)
- slicers:     ``slicer.binary`` config > names on PATH / install paths from slicer_search_paths()
"""

import glob
import logging
import os
import shutil

logger = logging.getLogger(__name__)

FREECADCMD_PATHS = [
    "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd",
    "/opt/freecad/usr/bin/freecadcmd",
    "/opt/freecad/bin/freecadcmd",
    "/usr/bin/freecadcmd",
    "/usr/local/bin/freecadcmd",
]

FREECAD_GUI_PATHS = [
    # macOS
    "/Applications/FreeCAD.app/Contents/MacOS/FreeCAD",
    # LinuxServer FreeCAD image
    "/opt/freecad/AppRun",
    "/opt/freecad/usr/bin/freecad",
    # Linux common locations
    "/usr/bin/freecad",
    "/usr/local/bin/freecad",
    "/opt/freecad/bin/freecad",
    # Snap/Flatpak
    "/snap/freecad/current/bin/freecad",
]

SLICER_PATHS = {
    "prusa": [
        "prusa-slicer",
        "PrusaSlicer",
        "/Applications/Original Prusa Drivers/PrusaSlicer.app/Contents/MacOS/PrusaSlicer",
        "/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer",
    ],
    "orca": [
        "orca-slicer",
        "OrcaSlicer",
        "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer",
    ],
}

# Relative to %PROGRAMFILES%
WINDOWS_SLICER_PATHS = {
    "prusa": [
        ("Prusa3D", "PrusaSlicer", "prusa-slicer-console.exe"),
        ("Prusa3D", "PrusaSlicer", "prusa-slicer.exe"),
    ],
    "orca": [("OrcaSlicer", "orca-slicer.exe")],
}


def _env(env):
    return os.environ if env is None else env


def _program_files(env):
    return env.get("PROGRAMFILES") or r"C:\Program Files"


def _windows_freecad_paths(env, exe_name):
    """FreeCAD installs live in versioned dirs ("FreeCAD 1.0"); newest version first."""
    roots = [_program_files(env)]
    if env.get("LOCALAPPDATA"):
        roots.append(os.path.join(env["LOCALAPPDATA"], "Programs"))
    paths = []
    for root in roots:
        paths.extend(sorted(glob.glob(os.path.join(root, "FreeCAD*", "bin", exe_name)), reverse=True))
    return paths


def _first_existing(paths):
    return next((p for p in paths if os.path.exists(p)), None)


def _with_override(env, var, paths):
    override = env.get(var)
    if not override:
        return paths
    if not (os.path.isfile(override) and os.access(override, os.X_OK)):
        logger.warning("%s=%s is not an executable file; falling back to auto-discovery", var, override)
        return paths
    return [override] + paths


def freecadcmd_search_paths(env=None):
    """Return freecadcmd candidates in search order."""
    env = _env(env)
    paths = _windows_freecad_paths(env, "freecadcmd.exe") if os.name == "nt" else list(FREECADCMD_PATHS)
    # PATH fallback for Linux/container installations
    on_path = shutil.which("freecadcmd", path=env.get("PATH"))
    if on_path and on_path not in paths:
        paths.append(on_path)
    return _with_override(env, "FREECAD_CMD", paths)


def find_freecadcmd(env=None, search_paths=None):
    """Return the first existing freecadcmd, or None."""
    return _first_existing(freecadcmd_search_paths(env) if search_paths is None else search_paths)


def freecad_gui_search_paths(env=None):
    """Return FreeCAD GUI binary candidates in search order."""
    env = _env(env)
    paths = _windows_freecad_paths(env, "FreeCAD.exe") if os.name == "nt" else list(FREECAD_GUI_PATHS)
    return _with_override(env, "FREECAD_GUI_BINARY", paths)


def find_freecad_gui_binary(env=None, search_paths=None):
    """Return the first existing FreeCAD GUI binary, or None."""
    return _first_existing(freecad_gui_search_paths(env) if search_paths is None else search_paths)


def slicer_search_paths(engine, env=None):
    """Return slicer candidates (PATH names and absolute paths) for engine 'prusa' or 'orca'."""
    env = _env(env)
    key = "prusa" if engine == "prusa" else "orca"
    paths = list(SLICER_PATHS[key])
    if os.name == "nt":
        paths.extend(os.path.join(_program_files(env), *rel) for rel in WINDOWS_SLICER_PATHS[key])
    return paths


def find_slicer_binary(engine, binary_override=None, env=None, search_paths=None):
    """Return the configured override, else the first slicer found on PATH or on disk, else None."""
    if binary_override:
        return binary_override
    env = _env(env)
    for candidate in slicer_search_paths(engine, env) if search_paths is None else search_paths:
        if os.path.isabs(candidate):
            if os.path.exists(candidate):
                return candidate
            continue
        resolved = shutil.which(candidate, path=env.get("PATH"))
        if resolved:
            return resolved
    return None
