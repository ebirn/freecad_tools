# Changelog

All notable changes to this project will be documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added

- `reusable-publish-release.yml`: new input `asset_paths` attaches selected files (for example 3MF plates, BOM
  CSV and PDF) as separate release assets. A pattern without a match or an asset name collision fails the job
  before the release changes. A rolling `nightly` run deletes the assets it did not upload.
  Symlinks, absolute patterns and `..` patterns are rejected, so no file from outside the checkout is published.
- Optional `plate: {size: [x, y]}` on an export item: the export and `--dry-run` fail before the 3MF file is
  written if a part lies outside the bed in X/Y after rotation and position, or if two parts share volume.
  All problems of an item, including missing bodies, are reported together (the dry run covers all items),
  with the part names and the distance over the edge or the shared volume. Also covers `body_source: properties` and repeated bodies. Without `plate`, nothing changes. The
  README now says correctly that `rotation` turns a body around the document origin with the fixed document
  axes (`Rz · Ry · Rx` for Euler) and `position` moves it from its place in the document (#64).
- Backward-compatibility regression suite (`tests/test_config_backward_compat.py`, fixtures in
  `tests/fixtures/legacy_configs/`) that pins legacy config names, `body_source` inference, both rotation formats,
  both `bom` forms and the removed `param1_name` style. README lists their status in a compatibility table.
- JSON Schema for `.freecad_tools/config.yml` (`tools/config.schema.json`, shipped in the wheel). `--dry-run` now
  also validates the config against it and reports errors with their location (`export[0].body_source: ...`).
  Adds the `jsonschema` runtime dependency. README explains how to reference the schema from editors.
- Binary discovery for `freecadcmd`, the FreeCAD GUI binary and PrusaSlicer/OrcaSlicer now lives in
  `tools/binary_discovery.py` with unit tests for search order and overrides. The `FREECAD_CMD` env var now
  overrides `freecadcmd` discovery, and Windows install locations are searched when running on Windows.
- `freecad-export --doctor` checks Python, `freecadcmd`, the FreeCAD GUI binary, `lib3mf`, slicers and the config
  file without exporting, prints a hint for each problem and exits non-zero if a required check fails.
  `--doctor --json` prints the report as JSON.
- `export.py --batch FILE` runs several export configs as one queue, one subprocess per job, with per-job
  status and duration, a final summary, `--continue-on-error`, and `--jobs N` for bounded parallelism (#14).
- `export.py --printables` builds an upload package for Printables.com from a `printables` config section: it
  stages existing outputs, converts the description Markdown to HTML and text, writes
  `printables_metadata.json` and a zip archive. Upload stays manual (#16).

### Changed

- A configured output that is not produced now fails the run with a non-zero exit code. Before, these runs
  exited 0 and CI stayed green without the file: a TechDraw PDF that failed (also when the GUI process crashed
  or no TechDraw page was exported), a BOM CSV that could not be extracted or written, a slicer run that exited
  0 without a G-code file, and an error while writing 3MF metadata. In `--gui-session run`, a TechDraw job that
  gets no result because the shared GUI session ended early also fails the run. A failed TechDraw PDF or BOM CSV
  does not stop the other items; at the end the run lists each missing output with its item name. A BOM
  extraction error no longer writes an empty or partial CSV. Screenshot failures stay warnings (#51).
- `--dry-run` now fails on unknown top-level config keys (`x-` extension keys are allowed) and on the removed
  `macros.generate_variant_configs.param1_name`/`param1_values` keys, which generate nothing since v0.6.0.
- `reusable-publish-release.yml`: a rolling release (`nightly`) is now a prerelease, also when an older run
  created it as a normal release. GitHub no longer shows it as "Latest", so `/releases/latest` links in a
  repository with only a nightly stop working.
- A body in `bodies` that does not exist, has no shape or cannot be exported is now an error: the export exits
  non-zero, names the item, source file and body, writes no 3MF file and removes a 3MF of that item left from an
  earlier run. A body with a null (empty) shape counts as "no shape". Before, the body was skipped with a
  warning. A config with a stale body name that exported before now fails. `--dry-run` now opens each source
  document, checks every configured name (`bodies`, `screenshots.bodies`, `techdraw.pages`, `bom.assembly`,
  `bom.spreadsheet_name`), reports all missing names with the available bodies, and exits non-zero (#62).
- `AGENTS.md` is now the only document for coding agents: it takes over the content of `CLAUDE.md`, which is
  removed, and is brought up to date with the current code, CI and merge rules.

### Fixed

- `reusable-publish-release.yml`: each rolling run moves the `nightly` tag to the commit it built, also when the
  release exists. `dry_run: true` now succeeds: it validates the bundle paths and export config and publishes
  nothing. The `release_tag` description no longer claims it sets the rolling tag.
- `reusable-publish-release.yml` no longer fails when `bundle_paths` lists a directory: the checksum step hashed
  the listed paths with `sha256sum` directly, which rejects directories. It now checksums every file inside them.
- Documentation works without another repository (#63): caller workflows `examples/workflows/ci.yml`, `nightly.yml`
  and `tag.yml`; README input tables for both reusable workflows; pinning of workflow and `container_image`;
  `techdraw_source` and `screenshot_source` reference; correct workflow, job and image tag names, pre-commit
  install command and example path. `tests/test_docs_examples.py` keeps these correct.
- A corrupt or unreadable `.FCStd` file now fails the export and `--dry-run` with a specific error that names
  the file ("corrupt or not a readable FCStd file") and exit code 1, instead of the generic exception traceback.
  The file is checked as a zip archive before FreeCAD opens it, so a truncated file that FreeCAD would load in
  part (with empty bodies) is reported too. A file without read permission gives "cannot read (permission
  denied)" (#54).
- Bodies with an `ExportRotation` property (`body_source: properties`) were exported almost unrotated: FreeCAD
  gives the rotation angle in radians, and it was used as degrees (45° became 0.785°). It is now converted to
  degrees (#64).
- Spreadsheet BOMs no longer show FreeCAD's leading `'` text marker, keep decimal and text quantities (a bad
  quantity no longer drops that row and all rows after it), keep the `fields` spelling as CSV header
  (`Material` was empty before), write the computed value of formula cells, and read more than eight fields.
  A failed formula gives an empty value and a warning. `nan` and `inf` quantities stay text. README documents
  the sheet layout.
- Every item with `bom:` now writes its CSV; before, the BOM was only written when the item also had
  `techdraw:`. This includes `--gui-only` runs. `--screenshots-only` still writes no BOM. A `bom` that is not a
  mapping or a list of mappings now stops the run with an error that names the item, before anything is written.
- `output_root` now applies to each entry of a `bom` list, to screenshots (the GUI subprocess re-read the YAML
  and ignored it) and to the default paths: `prints/<name>.3mf`, `techdraw.output_dir` `docs`, `bom.output`
  `docs/<name>_bom.csv` and `screenshots.output_dir` `prints/images`.
  **Behaviour change:** the default 3MF and the default screenshot folder were relative to the working
  directory; the default TechDraw and BOM paths were relative to the project root. All defaults are now
  relative to the output root, which is the project root when none is set. A run from another working
  directory, for example `fc_export.py --config .freecad_tools/export.yml`, now writes to
  `.freecad_tools/prints/`. With an output root, the default 3MF moves below it, so an `artifact_glob:
  prints/**` in a calling workflow no longer matches it.
- `--gui-session run` writes the TechDraw page PDFs to a temporary folder and removes it after the merge; before,
  they stayed in `test_output/_gui_pages/<name>/` below the project root. `screenshots: true` no longer
  crashes `--gui-session run`.

## [v0.6.0] - 2026-06-02

### Changed

- Export config auto-discovery now prefers `.freecad_tools/config.yml`, then `.freecad_tools/export.yml`, then
  `export_config.yml` for CLI and hook/manual runs.
- Named exports now require exactly one matching `export[].name`, producing clear errors for missing or duplicate names.
- `variant_array_assignment.py` now cleans stale generated array elements and hidden auto-delete `CopyOnChangeGroup`
  objects before assigning variant configurations.
- `variant_array_assignment.py` now tags newly-created managed `CopyOnChangeGroup` objects and defaults
  `LinkCopyOnChange` on so array elements keep independent configuration selections.
- `variant_array_assignment.py` strips FreeCAD spreadsheet forced-string prefixes from config names before assignment.
- Added `cleanup_untagged_copy_groups` for one-time cleanup of old untagged hidden Copy-on-Change groups.
- `generate_variant_configs.py` now supports a `parameters` config list with explicit `values` or inclusive
  `start`/`stop`/`step` ranges, and config names now work with any number of parameters.
- Removed legacy `param1_name`/`param1_values` handling from `generate_variant_configs.py` in favor of the single
  `parameters` list format.

## [v0.5.0] - 2026-05-03

### Added

- Optional `slicer:` post-export automation block with native-profile support for PrusaSlicer and OrcaSlicer.
- New CLI flag `--slicer-dry-run` to build/log slicer commands without executing slicers.
- `tools/gcode_bounds.py` utility and `just gcode-bounds` recipe to report XY extents from generated G-code.
- Real Orca execution integration coverage (with environment-aware skip when local slicer settings reject slice validity).
- `Justfile` recipes mirroring Makefile workflows plus export item helpers (`export-list`, `export-item`, `export-item-dry-run`).
- Prusa template settings fallback: when slicer profile overrides are omitted, slicer settings are loaded from `Metadata/Slic3r_PE.config` in template 3MF files via temporary `--load` config bundles.
- Orca template settings fallback: when `template` is set and no explicit config bundle is provided, slicer settings are loaded from `Metadata/Slic3r_PE.config` via temporary `--load-settings` bundles.
- Consumer-facing workflow `.github/workflows/build-3mf-artifacts.yml` for containerized 3MF artifact generation via `workflow_call`/`workflow_dispatch`.
- Container image workflow `.github/workflows/build-container-image.yml` to build and publish GHCR images for branches, main/default, and release tags.
- Multi-stage `Dockerfile` with two targets: `slim` (tooling) and `freecad` (FreeCAD-enabled runtime).
- Output-root override support for export outputs via CLI (`--output-root`), environment (`FREECAD_TOOLS_OUTPUT_ROOT`), and config (`output_root`) with precedence `CLI > env > config > project root`.

### Changed

- Slicer binary resolution now auto-detects common macOS app binaries and PATH names.
- `tests/export_test_config.yml` includes Prusa and Orca slicer examples with explicit profile/config patterns.
- Slicer precedence is now explicit: config profile overrides take priority; when omitted, template metadata config is used via temporary bundle load.
- 3MF artifact workflow now runs export commands inside container images (default `ghcr.io/ebirn/freecad_tools:freecad-latest`) and uses consistent defaults (`export_config.yml`, `prints/**`, dry-run true).
- Container publishing now emits variant-prefixed tags (`slim-*`, `freecad-*`) plus stable default-branch tags (`latest`, `freecad-latest`).
- Release workflows now upload both `.tar.gz` and `.zip` bundles and normalize bundle base names when extensions are provided.
- Release workflows now fail fast when required `bundle_paths` entries are missing, and log included paths before archiving.

### Docs

- AGENTS: expanded TDD guidance for new features (tests-first, fail-first, implement-to-green, and careful test design requirements).

### Fixed

- Orca slicing command generation now uses Orca-native CLI flags (`--slice`, `--outputdir`, `--load-settings`) instead of Prusa-only flags.
- Test-mode `sys.exit` mocking no longer crashes when `sys.exit` is a built-in callable.
- Integration tests now tolerate resolved absolute slicer binaries instead of requiring bare executable names.
- Batched GUI TechDraw merge now respects configured `techdraw.output_dir` instead of forcing `docs/`.
- Screenshot GUI subprocess now consumes explicit JSON config payloads, avoiding YAML fallback path issues that could target `/project/docs` under output-root CI runs.

## [v0.4.0] - 2026-05-01

### Added

- Body screenshot generation via FreeCAD GUI (`screenshots:` config) for publication-ready PNG/JPGs.
- `--name/-n` option to export a single named item from multi-item configs.
- `--list-exports` option to print configured export item names and exit.
- `--gui-only` and `--screenshots-only` modes to run GUI tasks without rebuilding 3MF output.
- `--gui-session item|run` mode to choose per-item GUI execution or a shared GUI session for the full run.
- Overall run statistics summary with aggregated timings for open/export/gui/shared-gui/total.
- `make export` target for practical full-feature export runs with test config.

### Changed

- README: Document GUI mode flags, `--gui-session`, and `make export` / `make clean` workflows.
- Shared GUI session runner now handles both TechDraw and screenshot tasks in one queued run path.

### Fixed

- Preserve CLI mode flags across `freecadcmd` re-exec via environment propagation.
- Fallback to identity transform in lib3mf build-item creation to avoid intermittent `invalid index` failures.

### Tests

- Add FreeCAD integration coverage for opening `examples/example.FCStd` and resolving exported bodies.
- Add regression tests for run-level timing summary formatting and shared GUI job payload construction.

## [v0.3.0] - 2026-04-28

### Added

- **Explicit Body Selection Mode** (Task #1): Add `body_source` config field and FreeCAD property-based body selection
  - `body_source: config` - Explicit body list in config (default when bodies present)
  - `body_source: properties` - Auto-select bodies with `ExportTo3MF=True` property
  - Support for `ExportCount` property to duplicate bodies
  - Support for `ExportRotation` (App::PropertyRotation) for axis+angle orientation
  - Backward compatible: infers mode from `bodies` list presence with deprecation warning
  - New macro: `macros/set_export_properties.py` for GUI/CLI property management
- **Axis+Angle Rotation Format**: Alternative to Euler angles, matches FreeCAD GUI display
  - Config format: `rotation: {axis: [x, y, z], angle: deg}`
  - Maintains backward compatibility with Euler `[x, y, z]` list format
  - Uses Rodrigues' rotation formula for unambiguous orientation
- **CLI Help and Argument Parsing** (Task #7): Added comprehensive command-line interface to `export.py` and `fc_export.py`
  - `argparse` integration with `--help` for self-documenting usage
  - `--config/-c PATH` flag to specify config file path
  - `--verbose/-v` flag for debug logging output
  - `--dry-run` flag to validate config without performing export
  - Config file auto-discovery from `.freecad_tools/export.yml` or `export_config.yml`
  - Backward compatible with existing positional config file argument
- **BOM Assembly Selection** (Task #6): Allow specifying which assembly to extract BOM from
  - Added `assembly` field to bom config to target specific assembly by name or label
  - Supports multiple BOM sections (list of config dicts) for multi-assembly documents
  - Backward compatible with existing single dict config
  - `extract_bom_from_assembly()` now accepts optional `assembly_name` parameter
- **Quality Metrics** (Task #2): Report mesh statistics and validate 3MF output structure
  - `convert_stl_to_lib3mf_mesh()` returns dict with vertex_count, triangle_count, file_size
  - `create_3mf_from_stls()` returns tuple of (success: bool, quality_metrics: dict)
  - `create_from_json_config()` returns tuple of (success: bool, quality_metrics: dict)
  - `validate_3mf_file()` checks ZIP structure, required files (3dmodel.model), metadata
  - `format_quality_report()` generates human-readable quality report with totals and per-body breakdown
  - Quality metrics logged at INFO level after successful exports
  - Added 5 new unit tests for quality metrics functions
- **BOM Assembly Column Mapping**: Fixed BOM extraction from Assembly::BomObject to map FreeCAD column names to standard fields
  - Maps BomObject columns (Index, Name, Description, File Name, Quantity) to standard names (index, label, description, file_name, quantity)
  - Ensures BOM data populates CSV correctly with config-specified field names
  - BOM CSV always created with headers, even when no data exists
  - BOM section always shown in PDF (displays "No BOM data available" if empty)
- **PDF Document Metadata**: Added metadata to PDF document properties
  - Title, Author, Subject (Version), Keywords (License), CreationDate fields
  - Producer and Creator set to "FreeCAD Tools"
  - Metadata extracted from config metadata and git info
  - Supports additional fields: License, Project, Description
- **Improved Console Logging**: Cleaner, more readable output
  - Section headers with `===` separators for major operations
  - Symbol indicators: → (action), ✓ (success), ✗ (failure), ⚠ (warning)
  - Removed module name prefix from console log format
  - File logging retains detailed format with timestamps and module names
- **Enhanced Test Coverage**: Added tests for BOM and PDF content verification
  - Tests verify BOM data appears in CSV files
  - Tests verify metadata and BOM appear in PDF text content
  - Tests verify PDF document metadata properties

### Fixed

- README: Python version corrected from 3.7 to 3.10+ (matches pyproject.toml)
- README: Added missing dependencies (pypdf, reportlab) to requirements list
- README: Documented `techdraw.instructions` config option for markdown in PDF reports
- README: Fixed installation instructions — replaced `requirements.txt` with `uv sync` / `pip install -e .`
- README: Added new tools to project structure (techdraw_export.py, techdraw_pdf.py, bom_utils.py)
- README: Removed duplicate "Full Configuration Reference" heading
- README: FreeCAD version note — v1.0+ required for Assembly BOM features
- README: Fixed BOM CSV column description — assembly source uses BomObject columns, not label/quantity
- README: Cleaned up outdated version history section

## [v0.2.0] - 2026-04-26

### Added

- **TechDraw PDF Export** (PR #6): Pixel-perfect technical drawing export via FreeCAD GUI binary
  - Two-step pipeline: `techdraw_export.py` (FreeCAD GUI) + `techdraw_pdf.py` (pypdf/reportlab)
  - Cover page with metadata, TOC, and inline BOM table
  - Assembly instructions from markdown files
  - Consistent page footers (title, page numbers, date/version)
  - Mixed landscape/portrait page support
- **Bill of Materials Generation** (PR #6): BOM extraction and CSV output
  - Primary: reads from Assembly::BomObject (respects user's FreeCAD BOM config)
  - Fallback: Spreadsheet → Part/Body inspection
  - CSV output with configurable fields
  - Config sections: `techdraw:` and `bom:` in export.yml
- **New dependencies**: `pypdf>=5.0`, `reportlab>=4.0`

## [v0.1.0] - 2026-04-26

First tagged release. Includes all features developed across PRs #1-#5.

### Added

- **3MF Export Pipeline**: Convert FreeCAD bodies to 3MF files with embedded mesh data via lib3mf C++ bindings
- **Body Orientation & Positioning** (PR #2): Specify rotation and position transforms per body in config
  - Intrinsic Euler rotation (X, Y, Z degrees)
  - Position offset (X, Y, Z mm)
  - Multiple copies of same body with different transforms
- **Template Metadata Merging** (PR #3): Merge printer settings from template 3MF files into exports
  - `read_metadata_from_3mf()` and `merge_metadata()` in lib3mf_utils.py
  - Export metadata takes precedence over template metadata
- **Git Metadata Integration**: Automatic embedding of commit, branch, tags, remote URL in 3MF
  - `git_utils.py` module for metadata extraction
- **3MF Metadata Embedding**: Custom metadata fields in config (Project, Author, Version, etc.)
- **Body Marking System**: Mark FreeCAD bodies with `ExportTo3MF=True` custom property
- **Macro Helper Module** (`macro_helper.py`):
  - PySide2 dialog UI system for configuration
  - YAML-based config file support
  - Object resolution by Name or Label
  - Custom property management
  - Exportable body discovery
- **Parametric Variant Macros**: `generate_variant_configs.py` and `variant_array_assignment.py` with config dialog support
- **Pre-commit Hooks**: Reusable hook definitions for automatic export on git push
- **GitHub Actions CI** (PRs #4, #5): Lint (ruff, yamllint, pylint) and unit test jobs on push/PR

### Changed

- Macros refactored to use macro_helper module
- Export config supports both simple string and object body specs
- Config file location: `.freecad_tools/export.yml` (with legacy `export_config.yml` fallback)

### Breaking Changes

None. All changes are backward compatible.
