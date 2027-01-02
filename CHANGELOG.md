# Changelog

All notable changes to this project will be documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

## [v0.13.0] - 2027-01-02

### Added

- Support marks: a helper body with the property `SupportFor` marks where another body needs print supports. The 3MF
  export paints these faces, and PrusaSlicer and OrcaSlicer put supports only there.

### Changed

- The caller workflows in `examples/workflows/`, the pre-commit example and the README pin `v0.12.0`.
  `diff.yml` also shows the pictures.

## [v0.12.0] - 2027-01-01

### Added

- `freecad-merge` merges two versions of a FreeCAD file by object and property, and FreeCAD calculates the result again.
  `freecad-merge --setup-git` makes `git merge` use it for `.FCStd` files. Changes of the same property on both sides are
  conflicts, which the report lists with their values.
- `freecad-diff --images FOLDER` draws the changed bodies of a document as a PNG: before, after, and the added and removed
  material. The position of a body makes no difference. `--colors` sets other colours than green and red.
- `reusable-diff-freecad.yml` shows these pictures in the pull request comment with the input `images: true`. This needs
  `contents: write`, because the pictures are on the branch `diff-images`.

### Fixed

- `freecad-diff` does not show a changed imported shape if FreeCAD only changed the state flags in its data.

### Changed

- The README contains only user documentation. The sections on tests, release checks and the project structure are
  removed: developers find this in `AGENTS.md`. Every export example sets `body_source`, so it logs no deprecation
  warning. The README now says not to commit the exports. Before, it gave both instructions (#132).

## [v0.11.0] - 2026-12-30

### Added

- `freecad-diff` shows the changes between two versions of a FreeCAD file as text: properties, expressions, spreadsheet
  cells, sketch constraints and geometry. It needs no FreeCAD. `freecad-diff --setup-git` makes `git diff`,
  `git show` and `git log -p` use it, for one repository or with `--global` for all.
- The reusable workflow `reusable-diff-freecad.yml` shows these changes in each pull request, as a job summary and as a
  comment. The caller workflow is `examples/workflows/diff.yml`.
- The `tools` container image contains git.

### Changed

- The caller workflows in `examples/workflows/`, the pre-commit example and the README pin `v0.10.0`. The caller
  workflows do not set `container_image`, because the version selects the image.
- The registry keeps the image of a commit without a Git tag for one day. Before, it was seven days. The cleanup runs
  after each image build. Before, it had only a schedule, which GitHub stopped in September 2026.

### Fixed

- The image cleanup stops if a request to GitHub or to the registry fails. Before, it could delete images that are in
  use. It also keeps the images of a branch with `/` in its name.
- Screenshots of items without `techdraw` do not use a FreeCAD function that FreeCAD 27.2 removes. The images do not
  change (#130).

## [v0.10.0] - 2026-12-30

### Added

- `freecad-export --inspect FILE.FCStd [--json]` lists the names that a config can use: bodies and other shapes with
  their bounding boxes and export properties, TechDraw pages, spreadsheets and assemblies. It needs no config (#88).
- The export and `--dry-run` log a warning if a configured body name is the Name of one object and the Label of
  another. The exported object and the exit code do not change. Before, there was no message (#88).

### Changed

- The default of `container_image` changes for callers that pin a version and do not set it. The reusable workflows
  now select the image from their own reference: `@vX.Y.Z` uses `freecad-vX.Y.Z`, a commit uses
  `freecad-<first 7 characters>`, and a branch uses `freecad-latest`. Before, the default was `freecad-latest` for
  every reference. If the image does not exist, the job fails (#95).
- The image cleanup keeps the images `freecad-<first 7 characters>` and `tools-<first 7 characters>` of commits
  that have a Git tag. Before, it could delete them after 7 days (#95).
- The caller workflows in `examples/workflows/`, the pre-commit example and the README pin `v0.9.0`. Before, they
  pinned `v0.8.2`.
- The pre-commit hooks check the config against the schema, like `freecad-export`. An unknown key fails the hook.
  Before, the hooks ignored it (#112). The check needs `jsonschema` in the `python3` on your `PATH`.
- A `screenshots` section without `enabled` renders screenshots in every mode. Before, the default mode
  `--gui-session item` skipped it without a message if the item had no `techdraw`. To turn it off, set
  `enabled: false`.
- A `template` that is not a complete 3MF file fails the item in the export and in `--dry-run`. Before, the output
  3MF had no slicer settings and the run exited 0.

### Removed

- The Git tag `release` is deleted. It pointed to `v0.5.0`. Use `@vX.Y.Z` or `@main` (#95).
- The export no longer merges the 3MF metadata entries of a `template` (for example the title) into the output. It
  still copies the slicer settings, and it still writes the `metadata` of the config and the git metadata. Before,
  the merge failed for PrusaSlicer projects, because lib3mf cannot read them. It worked only for templates that
  lib3mf can read, for example a 3MF that `freecad-export` wrote. If you use such a template, add the entries that
  you need to `metadata` in the config (#92).

### Fixed

- `bom.assembly` finds the BOM of the assembly with that Name or Label, or the BOM with that Name or Label. Before,
  no name matched: the export wrote an empty BOM CSV. In v0.9.0, the name of an assembly failed with `not found`.
- Screenshots show only the bodies and the background. Before, the FreeCAD navigation cube and the axis cross covered
  a part of each image. The FreeCAD preferences do not change (#115).
- A screenshot of a link or a body in a hidden assembly shows the part. Before, the image was empty and the run
  exited 0 (#114).
- If a body draws nothing in the 3D view, the run writes no screenshot of it, names the item and the body, and
  exits 1. An example is a whole assembly as body. Before, the run wrote an empty image and exited 0 (#114).
- A screenshot of a PartDesign body shows only its final shape. Before, an item without `techdraw` in
  `--gui-session item` also showed the sketches of the body.
- A failed run shows its messages also with `FREECAD_TOOLS_LOG_LEVEL=WARNING` or `ERROR`. Before, it exited 1 and
  the messages from FreeCAD were missing.

## [v0.9.0] - 2026-12-29

### Changed

- The caller workflows in `examples/workflows/`, the pre-commit example and the README pin `v0.8.2`. Before, they
  pinned `v0.7.0`.
- Every `freecad-export` run validates the config against the schema before FreeCAD starts, also `--list-exports`
  and `--printables`. A schema error exits 1. Before, only `--dry-run` made this check (#86).
- `--dry-run` stops after a schema error. Before, it also checked the names in the source documents (#86).
- Unknown keys in an export item, a body and their nested sections are errors, for example
  `export[0].plat: unknown key`. Keys that start with `x-` are allowed. Before, the tool ignored unknown keys (#86).
  This includes `enabled` under `bom` and `techdraw`, which never had an effect.
- An invalid `rotation` is an error: a wrong number of values, a value that is not a number (also a number in
  quotes), a missing `axis` or `angle`, or the axis `[0, 0, 0]`. Before, the export wrote the 3MF without the
  rotation and exited 0 (#86).
- An invalid `position` is an error: a wrong number of values, or a value that is not a number (also a number in
  quotes). Before, the export wrote the 3MF with the part unmoved and exited 0 (#86).
- The schema accepts an empty value for optional keys, for example `rotation:` or `documents:`. Before,
  `--dry-run` rejected some of them, but the export accepted them (#86).
- A wrong name in `bom.spreadsheet_name`, `bom.assembly`, `techdraw.pages` or `screenshots.bodies` fails the
  export with the error of `--dry-run`, and that output is not written. The other items are still exported.
  Before, the export wrote an empty BOM CSV, or a PDF without the page, and exited 0 (#93).
- `--dry-run` accepts a wrong `bom.assembly` with `bom.source: auto` if another source gives rows, as the export
  does. Before, it failed (#93).
- A configured screenshot that is not written fails the run, like a TechDraw PDF or a BOM CSV. An image of that
  item from an earlier run is removed. Before, the export logged a warning and exited 0 (#109).

### Fixed

- `screenshots.bodies` selects the bodies in the screenshot. Before, `--gui-session item` ignored the list and
  rendered the export bodies (#93).
- `screenshots.enabled: false` disables the screenshots in every mode. Before, `--gui-session run` and items with
  `techdraw` rendered them (#93).
- `--gui-session run` writes the screenshots of a document with a TechDraw page. Before, they failed with
  `Cannot access GUI view` (#109).
- Screenshots in `--gui-session run` show PartDesign bodies. Before, the image was empty (#109).
- `--gui-session run` exports the TechDraw pages of several items from one document. Before, FreeCAD could crash
  at the second item, and the outputs of all items in the session were lost (#109).

## [v0.8.2] - 2026-12-29

### Changed

- A `template` that does not exist fails the item in the export and in `--dry-run`, with
  `template file does not exist: <file>`. Before, the export logged a line and wrote a 3MF without the settings.

### Fixed

- The output 3MF contains the slicer settings of the template (`Metadata/Slic3r_PE.config`,
  `Metadata/project_settings.config`). Before, the export dropped them and PrusaSlicer sliced the 3MF with its
  default settings (#99).
- An item without a template gets a 3MF without slicer settings. The tool no longer falls back to
  `examples/default.3mf`, which holds the settings of one printer (#99).
- An export without a template writes the 3MF, with `rotation` and `position` applied. Before, a package
  installed with pip wrote only STL files and exited 1, because the default template is not in the wheel (#100).
- A template that exists only in `.freecad_tools/` is found. Before, the lookup used the current directory, not
  the project root (#100).
- The paths in `tests/export_test_config.yml` are relative to the project root, so `just export` finds its
  sources and templates again.
- `fc_export.log` and `bom_utils.log` are written as UTF-8. Before, they used the system encoding, and on
  Windows (cp1252) each log line with an arrow or a check mark raised `UnicodeEncodeError` (#101).

## [v0.8.1] - 2026-12-29

### Changed

- The package is on PyPI: install it with `pip install freecad-tools`. Before, the README gave a
  `pip install git+https://...` command.
- The PyPI project page shows a short description with links to the README and the changelog. Before, it showed
  the whole README.

### Fixed

- `release.yml` attaches the distributions to a new GitHub release in the call that creates it. Before, it
  uploaded them after the release was published, which an immutable release refuses. A run on a release that
  already has the distributions passes.

## [v0.8.0] - 2026-12-29

### Added

- Optional `documents: [{source, bodies}]` on an export item: bodies from other FCStd files go into the same 3MF
  file, after the bodies of `source`. The export and `--dry-run` fail with the item, document and body if a
  document is missing or corrupt, a body is missing, or two exported bodies have the same Label.
  TechDraw, screenshots and BOM use `source` only (#15).
- README section "Consumer Integration Guide": ordered setup steps for a FreeCAD project repository, from a
  local export to nightly and versioned releases, with pinning and upgrade steps (#45).
- AGENTS.md section "Agents in consumer repositories": a guide for agents that use freecad_tools in
  another repository, with a block to copy into that repository's `AGENTS.md` (#46).

### Changed

- A configured output that is not produced now fails the run with a non-zero exit code. Before, these runs
  exited 0 and CI stayed green without the file: a TechDraw PDF that failed (also when the GUI process crashed
  or no TechDraw page was exported), a BOM CSV that could not be extracted or written, a slicer run that exited
  0 without a G-code file, and a `techdraw.format` other than `pdf` (skipped with a warning). In
  `--gui-session run`, a TechDraw job that gets no result because the shared GUI session ended early, or
  because no GUI binary was found, also fails the run. A missing output, also a failed slicer run (before: the
  run stopped at once), does not stop the other items. At the end the run prints "Export Failed" and lists each
  missing output with its item name. A TechDraw PDF or BOM CSV of that item from an earlier run is removed. A
  BOM extraction error no longer writes an empty or partial CSV. In `--gui-session run`, a failed TechDraw page
  no longer gives a partial PDF. The config schema allows only `pdf` for `techdraw.format`. Screenshot failures
  stay warnings (#51).
- README.md and CHANGELOG.md use plain technical English. The README now says correctly that no release
  workflow runs `tools/release_validator.py`, where `skip_if_no_freecad` is defined, which property type
  `set_body_property` takes, and that `keep_stl` needs `stl_output_dir`. A test checks that every README link
  and anchor resolves.
- The caller workflows in `examples/workflows/` pin the reusable workflows to `@v0.7.0` and set
  `container_image: ghcr.io/ebirn/freecad_tools:freecad-v0.7.0`. Before, they used `@main` and the
  `freecad-latest` image. `examples/pre-commit-config.yaml.example` uses `rev: v0.7.0` (before: `v0.6.0`).
- README "Installation" installs the release from GitHub (`pip install
  git+https://github.com/ebirn/freecad_tools@v0.7.0` or the release wheel). The package is not on PyPI yet,
  so `pip install freecad-tools` failed.

### Fixed

- `release.yml` keeps the notes of an existing GitHub release. Before, each run replaced them with generated
  notes. It sets the generated notes only on a new release or a release with empty notes, and it still
  replaces the assets.
- `release.yml` reads the `release_tag` input from the environment and passes the repository to `gh`. Before,
  the input was expanded into the script, and `gh` had no repository because the job has no checkout.
- 3MF files now contain the git metadata and the config `metadata` entries. Before, lib3mf 2.x rejected every
  entry, so none was written, and the export logged only a warning. Names of the 3MF core specification (for
  example `Title`) have no namespace; all other names are in `https://github.com/ebirn/freecad_tools/3mf/metadata`.
  A name that lib3mf rejects fails the export, and the error names the key. When the lib3mf step fails, its
  error output is now logged at error level (#51).

## [v0.7.0] - 2026-12-29

### Added

- `reusable-publish-release.yml`: the new input `asset_paths` attaches selected files (for example 3MF plates,
  BOM CSV and PDF) to the release as separate assets. If a pattern matches no file, or two files get the same
  asset name, the job fails before the release changes. The job rejects symlinks, absolute patterns and `..`
  patterns, so it publishes no file from outside the checkout. A rolling `nightly` run deletes the assets that
  it did not upload.
- Print plate check: with `plate: {size: [x, y]}` on an export item, the export and `--dry-run` fail before
  they write the 3MF file if a part lies outside the bed in X/Y after rotation and position, or if two parts
  share volume. The error names the parts and gives the distance over the edge or the shared volume. The export
  reports all problems of an item together, missing bodies included. The dry run reports all items. The check
  also covers `body_source: properties` and repeated bodies. Without `plate`, nothing changes (#64).
- JSON Schema for `.freecad_tools/config.yml` (`tools/config.schema.json`, in the wheel). `--dry-run` also
  validates the config against it and reports each error with its location (`export[0].body_source: ...`).
  `--dry-run` now fails on unknown top-level keys (`x-` extension keys are allowed) and on the removed keys
  `macros.generate_variant_configs.param1_name`/`param1_values`, which generate nothing since v0.6.0. Before,
  it ignored them. The README explains how to use the schema in editors. New runtime dependency: `jsonschema`.
- `freecad-export --doctor` checks Python, `freecadcmd`, the FreeCAD GUI binary, `lib3mf`, the slicers and the
  config file without an export. It prints a hint for each problem and exits non-zero if a required check
  fails. `--doctor --json` prints the report as JSON.
- `export.py --batch FILE` runs several export configs as one queue, one subprocess per job. It logs the status
  and duration of each job and a summary at the end. `--continue-on-error` runs the remaining jobs after a
  failure, and `--jobs N` runs up to N jobs in parallel (#14).
- `export.py --printables` builds an upload package for Printables.com from a `printables` config section. It
  copies the existing outputs, converts the description Markdown to HTML and text, and writes
  `printables_metadata.json` and a zip archive. You upload the package by hand (#16).
- Backward-compatibility tests (`tests/test_config_backward_compat.py`, fixtures in
  `tests/fixtures/legacy_configs/`) for the legacy config names, the `body_source` inference, both rotation
  formats, both `bom` forms and the removed `param1_name` style. The README lists their status in a
  compatibility table.

### Changed

- A body in `bodies` that does not exist, has no shape (also a null shape) or cannot be exported is now an
  error. The export exits non-zero, names the item, the source file and the body, and writes no 3MF file. It
  also removes a 3MF file of that item from an earlier run. Before, the export skipped the body with a warning,
  so a config with a stale body name that exported before now fails. `--dry-run` now opens each source
  document and checks every configured name (`bodies`, `screenshots.bodies`, `techdraw.pages`, `bom.assembly`,
  `bom.spreadsheet_name`). It reports all missing names with the available bodies and exits non-zero (#62).
- `reusable-publish-release.yml`: the rolling release `nightly` is now a prerelease, also if an older run
  created it as a normal release. GitHub no longer shows it as "Latest", so `/releases/latest` links in a
  repository with only a nightly release stop working.
- The search for `freecadcmd`, the FreeCAD GUI binary and PrusaSlicer/OrcaSlicer is now in
  `tools/binary_discovery.py`, with unit tests for the search order and the overrides. The `FREECAD_CMD` env
  var now overrides the search for `freecadcmd`. On Windows, the search now includes the Windows install
  locations.
- `AGENTS.md` is now the only document for coding agents. It takes over the content of `CLAUDE.md`, which is
  removed, and describes the current code, CI and merge rules.

### Fixed

- Bodies with an `ExportRotation` property (`body_source: properties`) were exported almost unrotated. FreeCAD
  gives the angle in radians, and the export used it as degrees (45° became 0.785°). The export now converts it
  to degrees. The README now says correctly that `rotation` turns a body around the document origin with the
  fixed document axes (`Rz · Ry · Rx` for Euler), and that `position` moves the body from its place in the
  document (#64).
- `output_root` now applies to each entry of a `bom` list, to screenshots (the GUI subprocess read the YAML
  again and ignored `output_root`) and to the default paths: `prints/<name>.3mf`, `techdraw.output_dir`
  `docs`, `bom.output` `docs/<name>_bom.csv` and `screenshots.output_dir` `prints/images`.
  **Behaviour change:** before, the default 3MF and the default screenshot folder were relative to the working
  directory, and the default TechDraw and BOM paths were relative to the project root. Now all defaults are
  relative to the output root, which is the project root when none is set. A run from another working
  directory, for example `fc_export.py --config .freecad_tools/export.yml`, now writes to
  `.freecad_tools/prints/`. With an output root, the default 3MF moves below it, so an `artifact_glob:
  prints/**` in a calling workflow no longer matches it.
- Every item with `bom:` now writes its CSV, also in `--gui-only` runs. Before, the export wrote the BOM only
  if the item also had `techdraw:`. `--screenshots-only` still writes no BOM. A `bom` that is not a mapping or
  a list of mappings now stops the run with an error that names the item, before the export writes anything.
- Spreadsheet BOMs:
  - The CSV no longer shows the leading `'` text marker of FreeCAD.
  - Decimal and text quantities stay. Before, a bad quantity dropped its row and all rows after it. `nan` and
    `inf` quantities stay text.
  - The CSV header uses the `fields` spelling of the config. Before, `Material` was empty.
  - Formula cells give their computed value. A failed formula gives an empty value and a warning.
  - The reader takes more than eight fields.
  - The README documents the sheet layout.
- A corrupt or unreadable `.FCStd` file now fails the export and `--dry-run` with exit code 1 and an error that
  names the file ("corrupt or not a readable FCStd file"). Before, the error was a generic traceback. The export
  checks the file as a zip archive before FreeCAD opens it, so it also reports a truncated file that FreeCAD
  would load in part (with empty bodies). A file without read permission gives "cannot read (permission
  denied)" (#54).
- `reusable-publish-release.yml`:
  - Each rolling run moves the `nightly` tag to the commit that it built, also if the release exists.
  - `dry_run: true` now succeeds. It validates the bundle paths and the export config and publishes nothing.
  - A directory in `bundle_paths` no longer fails the checksum step. Before, the step gave the listed paths to
    `sha256sum`, which rejects directories. Now it checksums every file inside them.
  - The `release_tag` description no longer claims that it sets the rolling tag.
- `--gui-session run` writes the TechDraw page PDFs to a temporary folder and removes it after the merge.
  Before, they stayed in `test_output/_gui_pages/<name>/` below the project root. `screenshots: true` no longer
  crashes `--gui-session run`.
- The documentation works without another repository (#63). New: the caller workflows
  `examples/workflows/ci.yml`, `nightly.yml` and `tag.yml`, the README input tables for both reusable
  workflows, the pinning of the workflow and `container_image`, and the reference of `techdraw_source` and
  `screenshot_source`. Corrected: the workflow, job and image tag names, the pre-commit install command and an
  example path. `tests/test_docs_examples.py` keeps them correct.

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
- **CLI Help and Argument Parsing** (Task #7): Added a command-line interface to `export.py` and `fc_export.py`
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
