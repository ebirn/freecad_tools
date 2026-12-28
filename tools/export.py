#!/usr/bin/env python3
"""
export.py - Unified entry point for FreeCAD 3MF export workflow.

This script provides a single command to export FreeCAD documents to 3MF format
with optional printer settings preservation and STL file generation.

Usage:
    python3 export.py                    # Run with auto-discovered config
    python3 export.py <config_file>      # Run with custom config file
    python3 export.py --config exports.yml  # Run with config flag

The config file should be YAML format. See README.md for full configuration options.
"""

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

# Import the sibling module from this file's own folder, never another installed `tools` package.
if __package__:
    from . import batch_runner
else:  # run as a script: tools/ is sys.path[0]
    import batch_runner  # pylint: disable=import-error


def get_config_candidates():
    """Return config auto-discovery candidates in priority order."""
    return [
        Path(".freecad_tools") / "config.yml",
        Path(".freecad_tools") / "export.yml",
        Path("export_config.yml"),
    ]


def discover_config_file(project_root: Path):
    """Return the first existing config file below project_root, or None."""
    for candidate in get_config_candidates():
        config_path = project_root / candidate
        if config_path.exists():
            return config_path.resolve()
    return None


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="python3 export.py",
        description="Export FreeCAD documents to 3MF format with embedded mesh data",
    )
    parser.add_argument(
        "config_file",
        nargs="?",
        default=None,
        help="Path to YAML export config file (default: auto-discover)",
    )
    parser.add_argument(
        "--config",
        "-c",
        type=str,
        default=None,
        help="Path to YAML export config file",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose/debug logging",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate config without performing export",
    )
    parser.add_argument(
        "--slicer-dry-run",
        action="store_true",
        help="Build slicer commands but do not execute slicers",
    )
    parser.add_argument(
        "--name",
        "-n",
        type=str,
        default=None,
        help="Export only the item with this name (from multi-item config)",
    )
    parser.add_argument(
        "--list-exports",
        action="store_true",
        help="List export item names from config and exit",
    )
    parser.add_argument(
        "--gui-only",
        action="store_true",
        help="Run only GUI-dependent tasks (TechDraw/screenshots), skip 3MF export",
    )
    parser.add_argument(
        "--screenshots-only",
        action="store_true",
        help="Run only screenshot GUI tasks, skip 3MF export and TechDraw",
    )
    parser.add_argument(
        "--gui-session",
        choices=["item", "run"],
        default="item",
        help="GUI session scope: per-item (default) or single session per run",
    )
    parser.add_argument(
        "--output-root",
        type=str,
        default=None,
        help="Override output base directory for generated files",
    )
    parser.add_argument(
        "--batch",
        type=str,
        default=None,
        help="Run every job listed in this batch YAML file (see README)",
    )
    parser.add_argument(
        "--jobs",
        "-j",
        type=int,
        default=None,
        help="Batch mode: number of jobs to run in parallel (default: 1)",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Batch mode: keep running remaining jobs after a job fails",
    )
    args = parser.parse_args()
    if args.batch:
        ignored = {
            "a config file": args.config_file or args.config,
            "--name": args.name,
            "--list-exports": args.list_exports,
            "--output-root": args.output_root,
            "--gui-only": args.gui_only,
            "--screenshots-only": args.screenshots_only,
        }
        used = [flag for flag, value in ignored.items() if value]
        if used:
            parser.error(f"--batch cannot be combined with {', '.join(used)} (set config/output_root per job)")
        if args.jobs is not None and args.jobs < 1:
            parser.error("--jobs must be at least 1")
    elif args.jobs is not None or args.continue_on_error:
        parser.error("--jobs and --continue-on-error need --batch")
    return args


def main():
    args = parse_args()

    # Configure basic logging
    # Priority: CLI --verbose flag > environment variable > default INFO
    if args.verbose:
        log_level = logging.DEBUG
    else:
        log_level_name = os.environ.get("FREECAD_TOOLS_LOG_LEVEL", "INFO")
        try:
            log_level = getattr(logging, log_level_name.upper())
        except AttributeError:
            log_level = logging.INFO

    logging.basicConfig(level=log_level, format="%(levelname)s: %(message)s")
    logger = logging.getLogger(__name__)

    if args.batch:
        # Per-job flags that make sense for every job in the batch.
        extra_args = [
            flag
            for flag, on in (
                ("--dry-run", args.dry_run),
                ("--slicer-dry-run", args.slicer_dry_run),
                ("-v", args.verbose),
            )
            if on
        ]
        sys.exit(
            batch_runner.run_batch(
                Path(args.batch), jobs=args.jobs or 1, continue_on_error=args.continue_on_error, extra_args=extra_args
            )
        )

    # Determine the script directory
    SCRIPT_DIR = Path(__file__).parent.absolute()  # noqa: N806

    # Find fc_export.py
    FC_EXPORT_SCRIPT = SCRIPT_DIR / "fc_export.py"  # noqa: N806

    if not FC_EXPORT_SCRIPT.exists():
        print(f"Error: fc_export.py not found at {FC_EXPORT_SCRIPT}", file=sys.stderr)
        sys.exit(1)

    # Determine config file to use
    CONFIG_FILE = None  # noqa: N806
    project_root_env = os.environ.get("FREECAD_TOOLS_PROJECT_ROOT")
    PROJECT_ROOT = Path(project_root_env).resolve() if project_root_env else Path.cwd()  # noqa: N806

    # Priority: --config flag > positional argument > auto-discovery
    config_from_flag = args.config if args.config else args.config_file

    if config_from_flag:
        CONFIG_FILE = Path(config_from_flag).resolve()  # noqa: N806
        if not CONFIG_FILE.exists():
            print(f"Error: Config file not found: {CONFIG_FILE}", file=sys.stderr)
            print("Use --help for usage information", file=sys.stderr)
            sys.exit(1)
        # Keep project root anchored to current working directory.
        # Config location should not redefine project root.

    else:
        CONFIG_FILE = discover_config_file(PROJECT_ROOT)  # noqa: N806

    logger.debug(f"PROJECT_ROOT: {PROJECT_ROOT}")
    logger.debug(f"CONFIG_FILE: {CONFIG_FILE}")

    # Handle dry-run mode
    if args.dry_run:
        env = os.environ.copy()
        env["FREECAD_TOOLS_DRY_RUN"] = "true"
        if args.verbose:
            env["FREECAD_TOOLS_LOG_LEVEL"] = "DEBUG"
        if args.slicer_dry_run:
            env["FREECAD_TOOLS_SLICER_DRY_RUN"] = "true"

        # Pass environment for config discovery
        env["FREECAD_TOOLS_PROJECT_ROOT"] = str(PROJECT_ROOT)
        env["FREECAD_TOOLS_LIB3MF_PYTHON"] = sys.executable
        if CONFIG_FILE:
            env["FREECAD_TOOLS_CONFIG"] = str(CONFIG_FILE)
        if args.name:
            env["FREECAD_TOOLS_NAME"] = args.name
        if args.output_root:
            env["FREECAD_TOOLS_OUTPUT_ROOT"] = args.output_root

        # Build arguments for fc_export.py - config first, then flags
        fc_args = [sys.executable, str(FC_EXPORT_SCRIPT)]
        if CONFIG_FILE:
            fc_args.append(str(CONFIG_FILE))
        fc_args.append("--dry-run")
        if args.list_exports:
            fc_args.append("--list-exports")
        if args.gui_only:
            fc_args.append("--gui-only")
        if args.screenshots_only:
            fc_args.append("--screenshots-only")
        if args.name:
            fc_args.extend(["--name", args.name])
        if args.gui_session:
            fc_args.extend(["--gui-session", args.gui_session])
        if args.slicer_dry_run:
            fc_args.append("--slicer-dry-run")
        if args.output_root:
            fc_args.extend(["--output-root", args.output_root])

        result = subprocess.run(fc_args, env=env, text=True)
        sys.exit(result.returncode)

    # Normal execution mode
    fc_args = [sys.executable, str(FC_EXPORT_SCRIPT)]
    if CONFIG_FILE:
        fc_args.append(str(CONFIG_FILE))
    if args.name:
        fc_args.append("--name")
        fc_args.append(args.name)
    if args.list_exports:
        fc_args.append("--list-exports")
    if args.gui_only:
        fc_args.append("--gui-only")
    if args.screenshots_only:
        fc_args.append("--screenshots-only")
    if args.gui_session:
        fc_args.extend(["--gui-session", args.gui_session])
    if args.slicer_dry_run:
        fc_args.append("--slicer-dry-run")
    if args.output_root:
        fc_args.extend(["--output-root", args.output_root])

    # Pass PROJECT_ROOT and CONFIG_FILE via environment variables for subprocess
    env = os.environ.copy()
    env["FREECAD_TOOLS_PROJECT_ROOT"] = str(PROJECT_ROOT)
    env["FREECAD_TOOLS_LIB3MF_PYTHON"] = sys.executable  # Pass original Python with lib3mf
    if CONFIG_FILE:
        env["FREECAD_TOOLS_CONFIG"] = str(CONFIG_FILE)
    if args.name:
        env["FREECAD_TOOLS_NAME"] = args.name
    if args.output_root:
        env["FREECAD_TOOLS_OUTPUT_ROOT"] = args.output_root
    if args.verbose:
        env["FREECAD_TOOLS_LOG_LEVEL"] = "DEBUG"
    if args.slicer_dry_run:
        env["FREECAD_TOOLS_SLICER_DRY_RUN"] = "true"

    # Run fc_export.py with the same Python interpreter
    result = subprocess.run(fc_args, env=env, text=True)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
