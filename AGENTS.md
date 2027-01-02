# AGENTS.md

Guidance for coding agents that work in this repository. User documentation is in `README.md`. Task tracking
is in GitHub Issues and the Development project, not in this file.

An agent that uses freecad_tools in another repository reads only "Agents in consumer repositories" at the end
of this file. All other sections are for agents that change freecad_tools itself.

## Project overview

`freecad_tools` exports FreeCAD (`.FCStd`) designs to 3MF for 3D printing (PrusaSlicer, OrcaSlicer). It also
exports TechDraw pages to PDF, renders screenshots, writes BOM CSV files, slices with PrusaSlicer or
OrcaSlicer, checks print plates, runs batch queues, builds a Printables upload package, and ships FreeCAD
macros for parametric variants, export properties and text engraving. GitHub reusable workflows build and
publish the outputs for consumer repositories.

## Commands

### Setup

```bash
uv sync --extra dev           # create .venv with runtime and dev dependencies (what CI runs)
source .venv/bin/activate
```

Dev dependencies: ruff, yamllint, pylint, pytest, pytest-cov, lxml (see `pyproject.toml`). Python 3.10 or
later. Never change FreeCAD's bundled Python (`/Applications/FreeCAD.app/Contents/Resources/bin/python`).

### Tests

```bash
make test                     # = make test-unit, no FreeCAD needed
python3 -m pytest tests/test_export_config.py -v                        # one file
python3 -m pytest tests/test_export_config.py::TestClass::test_name -v  # one test

make test-integration         # needs FreeCAD; runs tests/*_integration.py in freecadcmd
make test-all                 # unit + integration
```

`make test` runs `python3 -m pytest tests/ --ignore-glob='tests/*_integration.py'`. `PYTEST_FLAGS`
adds pytest flags. The `Justfile` has the same targets (`just test`, `just test-integration`, ...).
`FREECAD_CMD` sets the freecadcmd path for `make test-integration` (default
`/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd`).

CI unit test run with coverage (`.github/workflows/ci.yml`):

```bash
python -m pytest tests/ --ignore-glob='tests/*_integration.py' --cov=tools -q
```

For an HTML report in `htmlcov/` (git-ignored), add `--cov-report=html`.

New tests:

- Pure Python logic: a unit test in `tests/`. `tests/conftest.py` replaces the FreeCAD modules with mocks outside
  FreeCAD's Python and has the shared fixtures.
- Code that needs FreeCAD: a test in `tests/test_fc_export_integration.py`, marked with `@skip_if_no_freecad` (defined
  in that file). These tests mock the lib3mf subprocess, so FreeCAD's Python needs no lib3mf.

Tests that need FreeCAD, and where they run:

| Tests | CI (`.github/workflows/integration.yml`) | Local |
|-------|------------------------------------------|-------|
| `tests/test_fc_export_integration.py`, `tests/test_freecad_merge_integration.py`, `tests/test_support_marks_integration.py` | yes, in the `freecad-latest` image | `make test-integration` |
| `TestDryRunCli` in `tests/test_config_backward_compat.py` | yes | `make test`, skipped without freecadcmd |
| `--dry-run` of `tests/export_test_config.yml` and a real export of `basic_export` | yes | `just export-item basic_export` |
| `test_run_orca_slicer_real_execution` | no, skipped: the image has no OrcaSlicer | `make test-integration` |
| `tests/test_macros_bundled_python.py` | no | command below |
| Full export of `tests/export_test_config.yml` (slicers, screenshots, TechDraw) | no | `just export` |

`FREECAD_TOOLS_REQUIRE_FREECAD=1` makes these integration tests fail instead of skip when FreeCAD
is not found. The CI job sets it. The job takes FreeCAD from the image of the last `main` and the code from the
checkout.

Macro check with FreeCAD's bundled Python (must pass for every new macro import):

```bash
/Applications/FreeCAD.app/Contents/Resources/bin/python tests/test_macros_bundled_python.py
```

### Lint and format

CI runs these, in this order:

```bash
ruff check tools/ tests/ macros/
ruff format --check tools/ tests/ macros/
yamllint -c .yamllint .pre-commit-hooks.yaml .pre-commit-config.yaml
pylint --disable=all --enable=E,F tools/*.py
pylint --disable=all --enable=E,F --disable=E0401,E1101 macros/*.py
```

Fix with `ruff check --fix` and `ruff format`. Ruff and pylint settings are in `pyproject.toml` (line length
120). yamllint settings are in `.yamllint`.

### Exports (end to end)

```bash
just export                    # python3 tools/export.py tests/export_test_config.yml --gui-session run
just export-list               # list export item names
just export-item <name>
just export-item-dry-run <name>
just gcode-bounds test_output/gcode/<file>.gcode
just clean                     # rm -rf test_output/*
```

CLI: `python3 tools/export.py [config_file] [options]`, installed as `freecad-export`. Run
`python3 tools/export.py --help` for all options. The main modes:

- `--dry-run`: open each source document and check every configured name. No output is written.
  `--slicer-dry-run` builds slicer commands without running them.
- `--name X`, `--list-exports`, `--gui-only`, `--screenshots-only`, `--gui-session item|run`,
  `--output-root PATH`, `-v`.
- `--doctor [--json]`: check Python, freecadcmd, the FreeCAD GUI binary, lib3mf, slicers and the config.
- `--inspect FILE.FCStd [--json]`: list the bodies, TechDraw pages, spreadsheets and assemblies of a document. Needs
  no config. `export.py` passes the file in `FREECAD_TOOLS_INSPECT`, `fc_export.py` writes the result to a temporary
  JSON file (`FREECAD_TOOLS_INSPECT_RESULT`), and `export.py` prints it.
- `--batch FILE [--jobs N] [--continue-on-error]`: run several configs as one queue.
- `--printables`: build the Printables upload package from existing outputs.

`tools/freecad_diff.py`, installed as `freecad-diff`, is a separate CLI. It reads `Document.xml` from the `.FCStd` file.
Git runs it as a diff driver with any Python, so it imports only the standard library. When you change its output, check
that two saves of the same document give no difference.

`freecad-diff --images` imports `tools/freecad_visual.py`, which needs numpy, Pillow and manifold3d. It opens no document:
it takes the stored shapes from the archives. `tools/fc_shape_diff.py` compares them in freecadcmd, and
`tools/shape_align.py` finds the motion of a body. Rules for changes:

- A cut in FreeCAD can crash, hang, or give a wrong result without an error. Keep the check of the volumes, the timeout
  and the second way with meshes.
- The drawing uses no FreeCAD GUI, so that it works without a display and opens no window.

`tools/freecad_merge.py`, installed as `freecad-merge`, is the merge driver for git. It uses the property texts of
`freecad_diff.py` and imports only the standard library, too. It starts `tools/fc_recompute.py` in freecadcmd. Rules for
changes:

- Never drop an edit of theirs without a conflict or a note.
- freecadcmd saves no `GuiDocument.xml`. The view settings come from the merged file.
- FreeCAD reads the parts of the archive in the order in which the XML names them. `write_document()` keeps that order.
  In another order, shapes load as empty and FreeCAD shows no error.
- FreeCAD takes the position of an object from its stored shape when it opens a file. Copy the shape with the position.
- `tests/test_freecad_merge_integration.py` merges each pair of its `EDITS` with the real FreeCAD and compares the result
  with a document that got both edits in FreeCAD. If you add support for a kind of edit, add it to `EDITS`.

User documentation of each mode: README.md "Command-Line Interface", "Inspect a Document", "Batch Runs",
"Printables Upload Package", "Output Root Override", "Diagnosing setup issues".

### Release validation

```bash
python3 tools/release_validator.py --summary
python3 tools/release_validator.py --check version|changelog|unreleased|tests|all
python3 tools/release_validator.py --checksums FILE...   # SHA256 checksums
just release-check             # scripts/release_validator.sh: version and license sync
```

No workflow runs these checks, and a failed check does not stop a tagged release. Run them before you tag.

## Architecture

### Export pipeline (several processes, by design)

lib3mf and FreeCAD cannot run reliably in one interpreter. The pipeline uses separate processes:

```
tools/export.py (CLI, venv Python)
   | subprocess, same Python
tools/fc_export.py
   - if FreeCAD cannot be imported, it runs itself again with freecadcmd (no CLI args, env vars only)
   - loads the .FCStd, resolves bodies by Name or Label (resolve_object_identifier)
   - applies rotation and position, checks the print plate
   - finds the facets that need supports (tools/support_marks.py)
   - exports each body to a temporary STL (tessellation tolerance 0.1 % of the largest dimension, min 0.001 mm)
   | subprocess, Python from FREECAD_TOOLS_LIB3MF_PYTHON (else .venv/bin/python3)
tools/lib3mf_utils.py
   - parses the STL files, removes duplicate vertices (rounded to 4 decimals)
   - writes the 3MF with the lib3mf bindings (create_3mf_from_stls)
   - writes the config metadata and the git metadata that fc_export.py collects with tools/git_utils.py
   - paints the marked facets in the XML that lib3mf wrote (write_support_marks)
   - copies the slicer settings parts of the template with zipfile (copy_slicer_settings_from_template)
```

TechDraw PDF export and screenshots need the FreeCAD GUI binary, not freecadcmd. It runs headless with
`FreeCAD -c "...exec(open(script).read())..."`. `tools/gui_batch_export.py` runs the GUI tasks of one item
(`--gui-session item`, default). `tools/gui_batch_run.py` runs all GUI jobs of a run in one session
(`--gui-session run`).

`tools/export.py` validates the config with `validate_config_schema()` (jsonschema) in every mode that loads it,
before FreeCAD starts. `--batch` starts `export.py` for each job, so each job has the check. `--doctor` has its
own config check. `load_config()` rejects an invalid `rotation` or `position` itself, because `fc_export.py`
can run without `export.py`.

A missing body, a body without shape, or a corrupt or unreadable `.FCStd` file (`check_fcstd_readable()`) fails
the export and the dry run with a non-zero exit code. A failed item writes no 3MF and removes a 3MF left from
an earlier run.

### Key files

| File | Content |
|------|---------|
| `tools/export.py` | CLI entry, config discovery, schema check, `--doctor`, `--inspect`, `--batch`, `--printables` |
| `tools/fc_export.py` (about 3500 lines) | FreeCAD-side logic: config loading (`load_config()`), body resolution, transforms, plate check, STL export, `body_source` modes, slicer, TechDraw, screenshots, BOM extraction |
| `tools/lib3mf_utils.py` | STL to 3MF, metadata, support marks, slicer settings of the template |
| `tools/support_marks.py` | support marks: helper bodies with `SupportFor`, split of the faces, marked facets |
| `tools/config.schema.json` | JSON Schema for the config file, shipped in the wheel |
| `tools/binary_discovery.py` | search paths and overrides for freecadcmd, the GUI binary and slicers (stdlib only) |
| `tools/doctor.py` | `--doctor` checks |
| `tools/batch_runner.py` | `--batch` queue, one subprocess per job |
| `tools/printables.py` | Printables package: Markdown to HTML and text, metadata JSON, zip |
| `tools/techdraw_export.py`, `tools/techdraw_pdf.py` | TechDraw page export, PDF merge and cover page |
| `tools/body_screenshot.py` | GUI screenshot rendering |
| `tools/screenshot_view.py` | 3D view setup for all three screenshot scripts: hides overlays, shows only the bodies |
| `tools/bom_utils.py` | BOM CSV writing (assembly, spreadsheet, parts sources) |
| `tools/git_utils.py` | git commit, branch and tag metadata for the 3MF |
| `tools/gcode_bounds.py` | XY bounds of sliced G-code (binary-safe) |
| `tools/release_validator.py` | version, changelog and test checks for a release |

### Binary discovery

`tools/binary_discovery.py` holds all search paths. Order (first match wins):

- freecadcmd: `$FREECAD_CMD`, then `FREECADCMD_PATHS` (or the Windows install paths), then `freecadcmd` on PATH.
- GUI binary: `$FREECAD_GUI_BINARY`, then `FREECAD_GUI_PATHS` (or the Windows install paths).
- Slicers: `slicer.binary` in the config, then names on PATH and install paths.

An env override is used only if it names an executable file. Windows paths are searched only when
`os.name == "nt"`. Windows is unit-tested only; no CI runner runs a real export on Windows.

## Configuration

- Discovery order (`get_config_candidates()`): `.freecad_tools/config.yml`, `.freecad_tools/export.yml`
  (legacy), `export_config.yml` (legacy).
- Top-level keys: `export`, `output_root`, `printables`, `macros`, `$schema`. Unknown keys fail the
  schema check at the top level and in export items with their nested sections. Keys that start with `x-` are
  allowed. When the code reads a new key, add it to `tools/config.schema.json`.
- `output_root` (CLI `--output-root` > env `FREECAD_TOOLS_OUTPUT_ROOT` > config > project root) relocates all
  relative output paths: 3MF, STL, TechDraw, screenshots, BOM, slicer G-code. Default paths (for example
  `prints/<name>.3mf`) are relative to the output root.
- `body_source: config` uses the `bodies:` list. `body_source: properties` exports bodies with
  `ExportTo3MF=True` (set with `macros/set_export_properties.py`). If `body_source` is missing, it is
  inferred with a deprecation warning.
- A body is a string (Label or Name) or a mapping with `rotation` (Euler `[x, y, z]` or
  `{axis: [x, y, z], angle: deg}`) and `position: [x, y, z]`. Rotation turns the body around the document
  origin with fixed document axes.
- `plate: {size: [x, y]}` on an item: the export and the dry run fail if a part lies outside the bed or two
  parts share volume.
- A body with `SupportFor` (link to another body) marks where that body needs supports. The facet indices refer to
  the STL, so the conversion to 3MF must keep the order and the number of the triangles. Do not write the helper as a
  support enforcer volume: PrusaSlicer and OrcaSlicer expect different structures, and each prints the other one
  as solid material.
- `ExportRotation` angles come from FreeCAD in radians; `fc_export.py` converts them to degrees.

Full reference: README.md "Full Configuration Reference", "Configuration Schema", "Body Selection Modes",
"Backward Compatibility". Legacy config fixtures: `tests/fixtures/legacy_configs/`, pinned by
`tests/test_config_backward_compat.py`.

## Macros (`macros/`)

Macros run in FreeCAD's GUI from the Macro menu. They must work with FreeCAD's bundled Python only: no venv,
no pip packages. Bundled and usable: PyYAML, PySide6 or PySide2, numpy, the FreeCAD modules, the stdlib. Not
bundled: lib3mf. Rules:

1. Import only the stdlib and FreeCAD's bundled packages.
2. Handle a missing optional package (Qt is not available headless).
3. Add each new import to `tests/test_macros_bundled_python.py` and run it with the bundled Python. If it
   fails, the package is not bundled: do not use it, and ask the operator.

Files:

- `macro_helper.py`: shared helpers: config dialogs, object resolution by Name or Label, exportable-body
  discovery, loading of `.freecad_tools/config.yml` sections (`load_macro_config()`).
- `generate_variant_configs.py`, `variant_array_assignment.py`: parametric variants, configured in
  `macros.generate_variant_configs` and `macros.variant_array_assignment`.
- `set_export_properties.py`: sets `ExportTo3MF`, `ExportCount`, `ExportRotation` on bodies, from the GUI or
  from the command line.
- `text_stamp.py`: engraves text on a selected face with a pocket, configured in `macros.text_stamp`.

`package.xml` publishes `macros/` for the FreeCAD Addon Manager (`tests/test_addon_package.py`).
`generate_variant_configs.py`, `set_export_properties.py` and `variant_array_assignment.py` have a
`__Version__` header.

## FreeCAD automation gotchas

- Do not pass custom CLI args to freecadcmd: it parses argv strictly. Use env vars (`FREECAD_TOOLS_CONFIG`,
  `FREECAD_TOOLS_PROJECT_ROOT`, `FREECAD_TOOLS_NAME`, `FREECAD_TOOLS_DRY_RUN`, ...).
- Use `FreeCAD -c "exec(open(script).read())"`. A script path given to the GUI binary can open the full
  application, which does not exit.
- Do not start a nested Qt event loop. If needed, call `QApplication.processEvents()` a bounded number of times.
- `doc.recompute()` can hang in GUI builds. Make it opt-in.
- In `-c` mode, `FreeCADGui` can import without a 3D view. Create and activate one before
  `activeView().saveImage()`.
- In a document with a TechDraw page, the page is the active view and has no `saveImage()`. Take the 3D view
  from `gui_doc.mdiViewsOfType("Gui::View3DInventor")`.
- After `closeDocument()` of a document with a TechDraw page, the next `exportPageAsPdf()` in the same process
  can crash FreeCAD.
- A `PartDesign::Body` draws nothing while its `Tip` is hidden. An object draws nothing while its assembly, part or
  body is hidden.
- `sys.exit()` can leave a GUI subprocess running. Call `os._exit()` after the result file is written.
- FreeCAD can load a truncated `.FCStd` in part without an error. Check the zip archive before
  `FreeCAD.open()` (see `check_fcstd_readable()`).
- Ignore noisy optional framework warnings (for example a missing `3DconnexionNavlib.framework` on macOS)
  unless they block.

## Debugging

- `fc_export.py` writes `fc_export.log` in the current directory. `-v` sets debug logging.
- `keep_stl: true` keeps the intermediate STL files.
- `unzip -l output.3mf` shows the 3MF structure.

## Environment notes

- In a git worktree, set `VIRTUAL_ENV` to the worktree's own `.venv` before `uv sync`. An inherited
  `VIRTUAL_ENV` that points to another checkout makes uv install into the wrong venv.
- `make test-integration` needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` when a pytest plugin from the venv
  cannot load inside freecadcmd.
- Commits must be signed. A locked signing key can produce a commit whose signature does not verify, without
  an error. Check with `git log --format='%G? %h'` before you push: each commit must show `G`.

## Project conventions

- Test and dev run output goes in `test_output/` (git-ignored). Pytest tests use `tmp_path`,
  `tempfile.TemporaryDirectory()` or `test_output/`. Never write generated or debug files into `examples/`:
  it holds curated reference files only (`examples/config.yml`, `examples/example.FCStd`, caller workflows in
  `examples/workflows/`, ...).
- Use the `logging` module, not `print`, in new code in `tools/`.
- Use relative paths. Keep the subprocess split between FreeCAD Python and venv Python; do not merge it into
  one process.
- Keep backward compatibility with existing configs unless a breaking change is requested.
- TDD for non-trivial bug fixes and new features: write a failing test, confirm it fails for the right
  reason, implement until it passes, then run the full suite.
- Every new feature has unit or integration tests for its main function. Aim for 80 % or more on `tools/`,
  and 100 % on config parsing and on error handling and validation paths.
- Coverage floor: `fail_under` in `[tool.coverage.report]` in `pyproject.toml`. CI fails below it. Raise it
  when coverage rises; never lower it.
- Pin GitHub Actions to commit SHAs, with the version in a comment.

### Documentation rules

- Only four Markdown documentation files exist: `README.md` (user documentation), `AGENTS.md` (agent,
  process and architecture documentation), `TODO.md` (pointer to GitHub Issues), `CHANGELOG.md`. Do not
  create other documentation `.md` files and no `CLAUDE.md`. Two tracked `.md` files are not documentation:
  `examples/INSTRUCTIONS.md` (example input for TechDraw PDF and Printables) and
  `.claude/skills/setup-mcp-servers/SKILL.md` (an agent skill). `tests/test_docs_examples.py` pins this list.
- `tests/test_docs_examples.py` checks README.md and AGENTS.md: README config examples must validate and set `body_source`,
  workflow files and `examples/` or `templates/` paths named in the docs must exist, caller workflows must
  match the reusable workflow inputs, and the README input tables must list every `workflow_call` input with
  its default. When you change a reusable workflow input, update the README table in the same change.
  Relative links and `#anchor` links in README.md must resolve: if you rename a heading, update its links.
- Each user-facing change gets a line under `[Unreleased]` in `CHANGELOG.md` (Keep a Changelog sections:
  Added, Changed, Fixed) and, where needed, an update in `README.md`.

#### Writing style

Write documentation, CHANGELOG entries, and PR and issue text in plain technical English. Agents that have
the skill `agency:plain-technical-english` use it as the reference. The main rules:

- State each fact once. Link to the other place instead of repeating it.
- No ceremony and no marketing: no emoji, no "NEW!", no "comprehensive", no closing recap.
- Short, complete sentences in the active voice, with the real actor: at most 20 words in a step, 25 in a
  description.
- One term per thing. Do not change the term in the same text.
- Procedures are numbered steps, one action each, in the imperative. Put a condition first ("If ..., ...").
- No Latin abbreviations (e.g., i.e., etc.), no semicolons, no contractions.
- A CHANGELOG entry says what changed for the user and, if behaviour changed, what was true before.
- Leave code, commands, identifiers and quoted errors as they are.

## Pre-commit hooks

Install once per clone:

```bash
pre-commit install
pre-commit install --hook-type pre-push
pre-commit run --all-files
```

`.pre-commit-config.yaml` runs:

- On commit: gitleaks, ruff (`--fix`), ruff-format, yamllint (`--strict`), trailing-whitespace,
  end-of-file-fixer, check-yaml, check-json, check-added-large-files (1000 kB), and xmllint plus
  `scripts/validate-xsd.sh` for `package.xml`.
- On push: pylint errors and failures (`--disable=all --enable=E,F`) for `tools/` and `macros/`.

Do not use `--no-verify` unless the operator approves it for that case.

`.pre-commit-hooks.yaml` is a different file: it defines the `freecad-export` hooks that consumer
repositories use (scripts in `hooks/`). See README.md "Automatic Exports with Git Hooks".

## Git and pull request workflow

- Never commit or push without explicit approval from the operator. These are two separate approvals, also
  in one task: ask "Ready to commit?" and, after the commit, "Ready to push?".
- Commit messages follow Conventional Commits: `<type>(<scope>): <description>`, types `feat`, `fix`,
  `docs`, `style`, `refactor`, `test`, `chore`, `ci`. Reference the issue, for example `(#62)`.
- Feature branches: `agent_<feature_name>` (lowercase, underscores, one feature per branch), created from an
  up-to-date `main`. Do not reuse a branch for another feature.
- The "protect main" ruleset on `main` requires a pull request, signed commits and CodeQL results
  (`.github/workflows/codeql.yml`); it blocks force pushes and branch deletion. Linear history is not
  required. Pull requests are merged with merge commits, so the branch commits keep their signatures.
- Open a pull request with `gh pr create`. CI (`.github/workflows/ci.yml`) runs on push. Address review
  comments, then tell the operator that the pull request is ready.
- Agents do not merge: no `gh pr merge`, no `git merge` into `main`, unless the operator says so in the
  session. To update a feature branch, merging `origin/main` into it is allowed.
- After the operator merges: `git checkout main`, `git pull`, `git branch -d agent_<feature_name>`.

## Issue tracking

GitHub Issues and the Development project are the only task list. Do not track tasks in `AGENTS.md` or
`TODO.md`.

1. Pick a "Ready" issue first. Move an issue to "In Progress" only when you start to work on it.
2. When you start: comment with the plan and scope.
3. During work: comment on milestones, blockers and scope changes.
4. When done: comment with the commit SHA, move the issue to "Done", close it if the acceptance criteria are met.

New tasks use the "Development Task" issue template (`.github/ISSUE_TEMPLATE/task.yml`).

## Workflows

| Workflow | Purpose |
|----------|---------|
| `.github/workflows/ci.yml` | lint, format, pylint, unit tests with coverage, package build |
| `.github/workflows/integration.yml` | FreeCAD integration tests and one real export in the `freecad-latest` image. Not part of `ci.yml`, because the image build needs a green `CI` run |
| `.github/workflows/codeql.yml` | CodeQL for Python and workflows; required by the ruleset |
| `.github/workflows/release.yml` | on a `v*` tag: PyPI publish (`publish-pypi.yml`) and GitHub release with the distributions |
| `.github/workflows/build-container-image.yml` | container images to GHCR after CI passes |
| `.github/workflows/cleanup-container-images.yml` | after each image build and daily: deletes GHCR image versions older than one day, except the images of branches, open pull requests, Git tags and releases |
| `.github/workflows/reusable-build-3mf-artifacts.yml` | reusable: build outputs in a consumer repository |
| `.github/workflows/reusable-diff-freecad.yml` | reusable: show the changes of the `.FCStd` files of a pull request, in the `tools` image |
| `.github/workflows/reusable-publish-release.yml` | reusable: publish a rolling `nightly` prerelease (`is_rolling_release: true`) or a versioned release (`false`) |

The three reusable workflows are a consumer API:

- Keep existing caller inputs backward compatible unless a breaking change is requested.
- Do not use `tools/` scripts of this repository in `workflow_call` runs.
- Validate only caller inputs and outputs (for example `bundle_paths`, `asset_paths`, generated files).
- Write failure messages that a consumer maintainer can act on.
- The default of `container_image` is empty: `reusable-build-3mf-artifacts.yml` selects the image from
  `job.workflow_ref`. `actionlint` 1.7 does not know this property and reports it.
- In `reusable-publish-release.yml`, `dry_run: true` validates and publishes nothing, and publish runs for
  the same release are serialized (concurrency group).
- Caller examples are in `examples/workflows/`. Test end to end in the sandbox repository
  `https://github.com/ebirn/freecad_release_demo` (local checkout `~/projects/freecad_release_demo`).

User documentation: README.md "Reusable GitHub Workflows (for Consumer Repos)", "Publishing Runbooks".

## Release procedure

Do this only when the operator asks for a release.

- Semantic Versioning. `pyproject.toml` is the source of truth. Tags are `vX.Y.Z`; CHANGELOG headings are
  `## [vX.Y.Z] - YYYY-MM-DD`.

1. On a release branch from `main`, set the version in `pyproject.toml`, `package.xml` and every
   macro `__Version__` header (`grep -n __Version__ macros/*.py`). `just release-check` fails if they differ.
2. In `CHANGELOG.md`, rename `[Unreleased]` to `[vX.Y.Z] - YYYY-MM-DD` and add a new empty `[Unreleased]`
   section above it.
3. Run `make test`, the lint commands above, and `python3 tools/release_validator.py --check all`.
4. Commit `chore(release): prepare vX.Y.Z`, open a pull request; the operator merges it.
5. After approval, tag the merge commit on `main` and push the tag:

   ```bash
   git tag -a vX.Y.Z -m "Release vX.Y.Z"
   git push origin vX.Y.Z
   ```

   The tag starts `.github/workflows/release.yml`.
6. Make sure open follow-up work is captured in GitHub Issues.

## Documentation lookup

For library documentation (PyYAML, lib3mf, jsonschema, ruff, pylint), use an up-to-date source such as the
Context7 MCP server before relying on memory. FreeCAD is an external application, not a pip package.

## Agents in consumer repositories

Audience: an agent that works in a consumer repository, which uses freecad_tools to export its own FreeCAD
designs. You do not need the source of freecad_tools. Operator setup is in README.md "Reusable GitHub Workflows
(for Consumer Repos)" and "Publishing Runbooks (Operator Guide)".

To give the agents of a consumer repository this guide, copy this block into its `AGENTS.md`. Replace `main`
with the release tag that the repository pins:

```markdown
## FreeCAD exports

This repository exports its FreeCAD designs with freecad_tools. Before you change
`.freecad_tools/config.yml`, a `.FCStd` file or a workflow that calls freecad_tools, read and follow
https://github.com/ebirn/freecad_tools/blob/main/AGENTS.md#agents-in-consumer-repositories
```

### Command and project root

The CLI is `freecad-export` (`pip install freecad-tools`).
`python3 <freecad_tools>/tools/export.py` is the same command. Run it from the repository root. The project root is the current directory, or
`FREECAD_TOOLS_PROJECT_ROOT`. Relative paths in the config (`source`, `output`, `template`) resolve against the
project root, not against the config file. Log lines go to stderr and to `fc_export.log` in the current
directory.

### Check the environment

Run `freecad-export --doctor --json`. Add `--config PATH` if the config is not in a discovery location. stdout
is a JSON list. Each entry has the keys `name`, `status`, `detail`, `hint`. Parse stdout only: warnings go to
stderr.

- `status`: `ok`, `warn` (an optional check failed) or `missing` (a required check failed).
- Exit code: 0 if no entry is `missing`, else 1.

| `name` | Required when | Fix for `missing` |
|--------|---------------|-------------------|
| `python` | always | Use Python 3.10 or later. |
| `freecadcmd` | always | Install FreeCAD, or set `FREECAD_CMD` to the freecadcmd executable. |
| `freecad_gui` | an item has `techdraw` or `screenshots` | Set `FREECAD_GUI_BINARY` to the FreeCAD GUI executable. |
| `lib3mf` | a config was found | Install freecad-tools into the Python that runs `freecad-export`. |
| `slicer_prusa`, `slicer_orca` | an enabled slicer runs after the export | Install the slicer, or set `slicer.binary` in the config. |
| `config` | always | Fix the path or the YAML. The `detail` names the problem. |

Example entry: `{"name": "config", "status": "missing", "detail": "not found: /repo/nope.yml", "hint": "Check
the --config path"}`. If an override does not name an executable file, the tool ignores it and searches the
default paths. stderr then shows `FREECAD_CMD=/nonexistent is not an executable file; falling back to
auto-discovery`.

### Find names and sizes

Before you write or change names in the config, run `freecad-export --inspect FILE.FCStd --json`. It needs no config.
stdout is one JSON object, and log lines go to stderr. Exit 1 means that the file is missing or corrupt, and stdout is
empty.

- `objects`: names for `bodies` and `screenshots.bodies`, each with `name`, `label`, `type_id` and `bounding_box`
  (`min` and `max` as `[x, y, z]` in mm). A PartDesign body has the `type_id` `PartDesign::Body`. Use `bounding_box`
  to calculate `position` for an item with `plate`.
- `techdraw_pages`, `spreadsheets`, `assemblies`: names for `techdraw.pages`, `bom.spreadsheet_name` and `bom.assembly`.
- `ambiguous`: body names that select a different object than their Label says. Do not use an `identifier` from this
  list. Use the `name` of the object that you mean.

All keys: README.md "Inspect a Document".

### Safe loop

1. Edit the config. Take the names from `--inspect`.
2. Run `freecad-export --dry-run`. It validates the config against the schema, opens each source document,
   checks every configured name and the print plate, and reports all problems. It writes no output file, only
   `fc_export.log`. Exit 0 means valid. Exit 1 means that at least one `ERROR` line names a problem.
3. Run `freecad-export --list-exports` to see the item names. They are log lines on stderr (`INFO - <name>`).
   Exit 0.
4. Run `freecad-export --name X` to export one item. An unknown name logs `No export item found with name 'X'`
   and exits 1.
5. Run `freecad-export` to export all items.
6. Check the exit code and that each output file exists.

Exit 0 means that every item wrote its 3MF and its configured outputs. Exit 1 has two causes:

- An item failed: it has no 3MF (an old one is removed), and the items after it did not run.
- A TechDraw PDF, screenshot, BOM CSV or G-code file was not written: all items ran, and the log lists each
  missing file after `configured output(s) not produced`.

Every command in this loop checks the config against the schema first. If the check fails, the command logs
`Config schema error: ...` lines, does not start FreeCAD, and exits 1. It does not change output files from an
earlier run. Only `--dry-run` checks the configured names of all items before an export.

Other options: `--slicer-dry-run` builds slicer commands without running them. `--gui-only` runs only TechDraw
and screenshots (no 3MF). `--screenshots-only` runs only screenshots. `--output-root PATH` moves all outputs. `-v`
logs debug lines, among them how each name resolved.

### Errors and fixes

Messages are quoted from real runs; `<file>` stands for the absolute path.

| Message | Fix |
|---------|-----|
| `body 'Cub' not found in '<file>'`, followed by `available bodies in '<file>': Cube (Body), Sphere (Body001)` | Use a `name` from `freecad-export --inspect <file> --json`. |
| `body 'Sphere' is ambiguous in '<file>': the Name matches first, so the run uses Sphere001 (Sphere), not Sphere (Body001).` (a warning, the exit code does not change) | Use the Name of the object that you mean, here `Body001`. Each entry is `Label (Name)`. |
| `body 'Origin' has no shape in '<file>'` | Name a body with a solid, not a helper object. |
| `bom.spreadsheet_name 'Nope' not found (no Spreadsheet::Sheet with that Name or Label) in '<file>'` (also `bom.assembly`, `techdraw.pages`, `screenshots.bodies`) | Use the Name or Label of an object of that type. The export writes the other outputs and exits 1. |
| `source file does not exist: <file>` | Correct `source`. It is relative to the project root. |
| `template file does not exist: <file> (also not in .freecad_tools/)` | Correct `template`. It is relative to the project root. Without `template`, the 3MF has no slicer settings. |
| `cannot read template file: <file> (not a complete zip archive)` | Restore the template from git, or ask the operator for a good copy. |
| `cannot open '<file>': the file is corrupt or not a readable FCStd file (not a complete zip archive)` | Restore the file from git, or ask the operator for a good copy. Do not repair it. |
| `part 'Cube001' is 67.50 mm over the bed edge at X max (bed 5 x 5 mm)` | Change `position` or `rotation`, or correct `plate.size`. |
| `parts 'Cube001' and 'Cube001 #2' overlap: shared volume 125000.00 mm³` | Move one part with `position`. `#2` is the second copy of the same body. |
| `Config schema error: export[0].plat: unknown key (allowed: name, source, ...)` | Correct the key. Start your own keys with `x-`. |
| `Config schema error: export[0].bodies[1].rotation: [0, 0] is too short` | Correct the value at that path: item 0 of `export`, entry 1 of its `bodies`. |
| `Config file not found. Tried: .freecad_tools/config.yml, .freecad_tools/export.yml, export_config.yml` | Run from the repository root, or pass `--config PATH`. |
| `FreeCAD interpreter not found. Checked paths:` | Run `--doctor`, then set `FREECAD_CMD`. |
| `FreeCAD GUI binary not found. TechDraw PDF export requires the GUI binary.` | Set `FREECAD_GUI_BINARY`. |

A name is matched against object Names first, then against Labels (case-sensitive). The match can be an object
that is not the body you mean. In `examples/example.FCStd`, `Sphere` is the Label of body `Body001`, but it is
also the Name of a sphere feature, so `Sphere` exports the feature. The export and the dry run log a warning for such
a name, and `--inspect` lists it in `ambiguous`. Use the Name, here `Body001`.

### Troubleshooting order

1. If the exit code is not 0, read the `ERROR` lines in stderr or in `fc_export.log`.
2. If an `ERROR` line names FreeCAD, lib3mf or a slicer, run `freecad-export --doctor --json` and fix each
   `missing` entry.
3. If an `ERROR` line names a body, a file or a config path, run `freecad-export --dry-run` and fix the config.
4. If the exit code is 0 but an output is missing or wrong, read the `WARNING` lines. These problems do not
   change the exit code: `Screenshot may be blank/near-uniform: ...` and `body '...' is ambiguous in ...`.
5. Run again with `-v` to see how each name resolved.

### Config, output root and schema

- Discovery order: `.freecad_tools/config.yml`, `.freecad_tools/export.yml` (legacy), `export_config.yml`
  (legacy). `--config PATH` or a positional path skips discovery.
- Top-level keys: `export`, `output_root`, `printables`, `macros`, `$schema`, and keys that start with `x-`.
- Output root: `--output-root` > `FREECAD_TOOLS_OUTPUT_ROOT` > `output_root` in the config > project root. All
  relative output paths resolve against it. The default 3MF path is `prints/<name>.3mf`.
- Schema: `tools/config.schema.json` (JSON Schema draft 2020-12), shipped in the package. For editor
  validation, make this the first line of the config:
  `# yaml-language-server: $schema=https://raw.githubusercontent.com/ebirn/freecad_tools/main/tools/config.schema.json`.
  To validate from an agent, run `freecad-export --dry-run`: it checks more than the schema.
- Reference: README.md "Full Configuration Reference", "Body Selection Modes", "Configuration Schema", "Output
  Root Override".

### Rules

- Do not edit `.FCStd` files as text or with zip tools. FreeCAD writes them, and a broken file fails later
  without a clear error. Change a design in FreeCAD, or ask the operator.
- Do not edit generated files (3MF, PDF, screenshots, BOM CSV) by hand. Run the export again.
- Do not commit generated files unless the repository already tracks them (`git ls-files prints docs`). CI
  builds them.
- Do not run freecadcmd yourself with arguments: it rejects unknown arguments. Use `freecad-export`.
- Do not report success from a log without errors. Check the exit code and that each output file exists.
- Run `--dry-run` before every commit that changes the config, a `.FCStd` file or a body name.

### CI

The callers in `examples/workflows/` call the reusable workflows of freecad_tools:

| Caller | Calls | Effect |
|--------|-------|--------|
| `ci.yml` | `reusable-build-3mf-artifacts.yml` with `dry_run: true` | Runs `--dry-run --slicer-dry-run` in the container image. Writes and uploads nothing. |
| `nightly.yml` | `reusable-publish-release.yml` with `is_rolling_release: true` | Exports for real and replaces the assets of the release `nightly`. |
| `tag.yml` | `reusable-publish-release.yml` with `is_rolling_release: false` | Exports for real and publishes the release of the tag. |

Keep `dry_run: true` in the caller for pull requests: that run needs no FreeCAD on the runner and publishes
nothing.

The callers pin a release (`@vX.Y.Z`). Do not change the reference unless the operator asks. For versions after
`v0.9.0`, the reference also selects the container image if `container_image` is not set. See README.md "Pinning".
If the step "Pull container image" fails with `Cannot pull the container image`, correct the reference or
`container_image`.

A failed `validate-export / build-3mf-artifacts` job means that the dry run failed in CI. Open the "Run export"
step log, then run `freecad-export --dry-run` locally. If the log shows `Config file not found in caller
repository: <path>`, correct `config_path`.

The publish workflow builds the release assets from:

- Two bundles, `<bundle_name>.tar.gz` and `.zip` (with the tag in the name for a versioned release). They
  contain the repository files in `bundle_paths` and the export outputs in `generated_paths`. A missing bundle
  path fails with `Missing required bundle path: <path>`.
- One asset for each file that matches `asset_paths` (globs relative to the repository root). A pattern without
  a match fails with `asset_paths pattern matches no file: <pattern>`.

The export outputs come from the export job (artifact `freecad-tools-artifacts`, under `output_root`, default
`generated`), not from files in the repository.

### Environment variables

| Variable | Effect |
|----------|--------|
| `FREECAD_CMD` | Path to freecadcmd. Used only if it names an executable file. |
| `FREECAD_GUI_BINARY` | Path to the FreeCAD GUI executable (TechDraw, screenshots). Used only if it names an executable file. |
| `FREECAD_TOOLS_OUTPUT_ROOT` | Output root, below `--output-root` and above `output_root` in the config. |
| `FREECAD_TOOLS_PROJECT_ROOT` | Project root. Default: the current directory. |
| `FREECAD_TOOLS_LOG_LEVEL` | Log level, for example `DEBUG` or `WARNING`. Default `INFO`. Messages of a failed run always show. `-v` overrides it. |
| `FREECAD_TOOLS_TECHDRAW_TIMEOUT` | Timeout of the TechDraw GUI step in seconds. Default 300, minimum 60. |
| `FREECAD_TOOLS_SCREENSHOT_WATCHDOG_SECONDS` | Timeout of the screenshot GUI step in seconds. Default 180. |
| `FREECAD_TOOLS_SCREENSHOT_RECOMPUTE` | `true` recomputes the document before screenshots. Default `false`, because a recompute can hang in the GUI. |
| `FREECAD_TOOLS_LIB3MF_PYTHON` | Python with lib3mf for the 3MF step. `freecad-export` sets it to its own Python. |

`freecad-export` sets the other `FREECAD_TOOLS_*` variables for its subprocesses. Do not set them.
