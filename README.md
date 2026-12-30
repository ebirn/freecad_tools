# FreeCAD Tools for 3D Printing

Python tools that export FreeCAD designs to 3MF files for 3D printing with PrusaSlicer or OrcaSlicer.

## What It Does

**freecad_tools** gives you these functions:

- **3MF export**: exports FreeCAD bodies to 3MF files that PrusaSlicer opens directly
- **Body rotation and position**: sets the orientation and position of each body in the config, so you do not move parts in the slicer
- **Metadata**: writes project data (version, author) and git data into the 3MF file
- **TechDraw export**: exports technical drawings to PDF
- **Bill of materials**: writes a BOM CSV from assemblies, with custom fields
- **Body marking**: marks bodies in FreeCAD, so that the export finds them without a body list
- **Parametric variants**: generates design variants with FreeCAD macros
- **Text engraving**: engraves text on parts with a font file of your choice
- **Templates**: keeps the PrusaSlicer printer settings of a template 3MF file
- **Readable diffs**: shows what changed in a FreeCAD file, in `git diff` and in pull requests
- **Git data**: writes the commit hash, branch and tags into each export
- **Automation**: runs the export from a pre-commit hook on `git push`

---

## Quick Start

### Basic Setup

1. **Copy the example config** to your FreeCAD project:
   ```bash
   mkdir -p MyProject/.freecad_tools
   cp /path/to/freecad_tools/examples/config.yml MyProject/.freecad_tools/config.yml
   ```

2. **Edit the config** to specify your FreeCAD file and bodies:
   ```yaml
   export:
     - name: MyAntenna
       source: MyAntenna.FCStd
       bodies:
         - Feed001
         - Cover001
       output: prints/MyAntenna.3mf
   ```

3. **Run the export**:
   ```bash
   cd MyProject
   python3 /path/to/freecad_tools/tools/export.py
   ```

4. **Open in PrusaSlicer**:
   ```bash
   open prints/MyAntenna.3mf
   ```

The 3MF file is ready for printing.

---

## Consumer Integration Guide

This guide sets up `freecad_tools` in your FreeCAD project repository. At the end, you have a local
export, an export on each `git push`, a check of each pull request, a nightly release and versioned
releases. Each step gives the command or the file to copy, the expected result, and the reference section.
If an AI agent works in your repository, give it the instructions in [AGENTS.md](AGENTS.md).

You need FreeCAD, Python 3.10 or newer, [uv](https://docs.astral.sh/uv/), and a GitHub repository for your
project. The [demo repository](https://github.com/ebirn/freecad_release_demo) shows a working setup.
In the commands, `/path/to/freecad_tools` is your local clone of this repository.

### Step 1: Install freecad_tools locally

1. Clone the repository: `git clone https://github.com/ebirn/freecad_tools.git`.
2. In the clone, install the dependencies: `uv sync`.
3. Check the environment: `/path/to/freecad_tools/.venv/bin/freecad-export --doctor`.

Expected result: the report ends with `Result: OK`. Without a config, `warn` lines are normal. If a line
shows `missing`, follow its hint. Reference:
[Option 2: Clone and install from source](#option-2-clone-and-install-from-source),
[Diagnosing setup issues](#diagnosing-setup-issues).

### Step 2: Export locally

Run these commands in the root of your project repository. In these steps, `freecad-export` stands for
`/path/to/freecad_tools/.venv/bin/freecad-export`. If you activate the virtual environment of the clone
(see Step 3), `freecad-export` works as it is.

1. Create the config directory: `mkdir -p .freecad_tools`.
2. Copy the [minimal config](#caller-workflows-to-copy) to `.freecad_tools/config.yml`.
3. Set `source` to your `.FCStd` file and `bodies` to the Label or Name of each body. To try the guide
   first, copy `/path/to/freecad_tools/examples/example.FCStd` into your project and keep the config
   as it is.
4. List the export items: `freecad-export --list-exports`. Expected result: a log line with the item
   name, `INFO - example`.
5. Check the config without export: `freecad-export --dry-run`. Expected result: exit code 0 and
   `Config validation passed. Run without --dry-run to perform export.`
6. Export: `freecad-export`. Expected result: the file `prints/example.3mf`.
7. Add `fc_export.log` and `prints/` to `.gitignore`. Each run writes the log file into the project root.

If a body name is wrong, the dry run exits with 1 and logs `body '<name>' not found in '<file>'`.
For all config keys, see [`examples/config.yml`](examples/config.yml) and the
[Full Configuration Reference](#full-configuration-reference). For editor completion, see
[Configuration Schema](#configuration-schema).

### Step 3: Export on each push

The hooks run with the `python3` on your `PATH`. That `python3` needs PyYAML, `jsonschema` and `lib3mf`. The virtual
environment of the clone has them: activate it with `source /path/to/freecad_tools/.venv/bin/activate`.

1. Copy the hook config:
   `cp /path/to/freecad_tools/examples/pre-commit-config.yaml.example .pre-commit-config.yaml`.
2. Install pre-commit: `pip install pre-commit`.
3. Install the hook: `pre-commit install --hook-type pre-push`. Expected result:
   `pre-commit installed at .git/hooks/pre-push`.
4. Run the hook once: `pre-commit run freecad-export-manual --hook-stage manual`. Expected result:
   `FreeCAD 3MF Export (Manual)....Passed`.

The hook fails with `files were modified by this hook` if the export changes a file that git tracks.
Step 2 puts the outputs and the log file into `.gitignore` to prevent this. Reference:
[1. Automatic Exports with Git Hooks](#1-automatic-exports-with-git-hooks).

### Step 4: Check each pull request

1. Copy [`examples/workflows/ci.yml`](examples/workflows/ci.yml) into the directory
   `.github/workflows/` of your repository.
2. Commit the `.FCStd` file, `.freecad_tools/config.yml`, `.gitignore`, a `README.md` and the workflow.
3. Push a branch and open a pull request.

Expected result: the check `validate-export / build-3mf-artifacts` passes. It runs the dry run of step 2
in the `freecad` container image and writes no files. If a body name is wrong, the check fails with
`body '<name>' not found in '<file>'`. Reference:
[Reusable GitHub Workflows (for Consumer Repos)](#reusable-github-workflows-for-consumer-repos).

### Step 5: Publish a nightly release

1. Copy [`examples/workflows/nightly.yml`](examples/workflows/nightly.yml) into the directory
   `.github/workflows/` of your repository.
2. In `bundle_paths`, replace `MyProject.FCStd` with the name of your `.FCStd` file.
3. Set `bundle_name` to the file name that the release assets get.
4. Merge the change into `main`.
5. Start the workflow once by hand: `gh workflow run nightly.yml`.

Expected result: a prerelease named `nightly` with the assets `<bundle_name>.zip` and `<bundle_name>.tar.gz`.
After that, the workflow runs every night.

`bundle_paths` lists repository files for the bundle. Each one must exist, or the run fails.
`generated_paths` lists export outputs. Missing ones are skipped. Reference:
[Inputs of `reusable-publish-release.yml`](#inputs-of-reusable-publish-releaseyml),
[Nightly Release Runbook](#nightly-release-runbook).

### Step 6: Publish versioned releases

1. Copy [`examples/workflows/tag.yml`](examples/workflows/tag.yml) into the directory
   `.github/workflows/` of your repository.
2. Change `bundle_paths` and `bundle_name` as in step 5, and merge the change into `main`.
3. Tag a commit on `main` and push the tag: `git tag v1.0.0 && git push origin v1.0.0`.

Expected result: a release `v1.0.0` with the assets `<bundle_name>-v1.0.0.zip` and
`<bundle_name>-v1.0.0.tar.gz`. Reference: [Tagged Release Runbook](#tagged-release-runbook).

### Pin the freecad_tools version

Your repository refers to `freecad_tools` in two places:

| Place | Value in the examples |
| --- | --- |
| `uses:` in the workflows | `@v0.10.0` |
| `rev:` in `.pre-commit-config.yaml` | `v0.10.0` |

The workflow reference also selects the container image. If you upgrade from `v0.9.0` or older, remove
`container_image` from your workflows. Reference: [Pinning](#pinning).

### Upgrade freecad_tools

Do these steps when you change the pinned version:

1. Read [`CHANGELOG.md`](CHANGELOG.md) from your version to the new one. Look for changed config keys,
   changed workflow inputs and the sections `Breaking Changes` and `Changed`.
2. In the clone, check out the new version: `git fetch --tags && git checkout vX.Y.Z && uv sync`.
3. In your project, run `freecad-export --doctor --config .freecad_tools/config.yml` and
   `freecad-export --dry-run`. The dry run also validates the config against the schema.
4. Fix each error and each deprecation warning. Reference: [Backward Compatibility](#backward-compatibility).
5. On a branch, change the two places in the table above and open a pull request. Expected result:
   the pull request check of Step 4 passes with the new version.
6. Merge the pull request, then start the nightly workflow by hand: `gh workflow run nightly.yml`.

---

## Command-Line Interface

### Quick Reference

```bash
# Auto-discover config in current directory
python3 tools/export.py

# Specify config file
python3 tools/export.py path/to/config.yml
python3 tools/export.py --config path/to/config.yml

# Validate config without exporting: opens each source document and checks every
# configured name (bodies, screenshots.bodies, techdraw.pages, bom.assembly,
# bom.spreadsheet_name), reports all missing names, exits non-zero if any is missing
python3 tools/export.py path/to/config.yml --dry-run

# Build slicer commands but do not execute slicers
python3 tools/export.py path/to/config.yml --slicer-dry-run

# Verbose logging
python3 tools/export.py path/to/config.yml --verbose
python3 tools/export.py path/to/config.yml -v

# List available export item names
python3 tools/export.py path/to/config.yml --list-exports

# Export only one item by export[].name
python3 tools/export.py --config .freecad_tools/config.yml --name Moxon_OE1EBG_round

# Run only GUI tasks (screenshots + TechDraw), skip 3MF rebuild
python3 tools/export.py path/to/config.yml --gui-only

# Run only screenshots, skip 3MF and TechDraw
python3 tools/export.py path/to/config.yml --screenshots-only

# Queue GUI work and run one shared GUI session for the full run
python3 tools/export.py path/to/config.yml --gui-session run

# Redirect all generated outputs (prints/docs/images/bom/gcode)
python3 tools/export.py path/to/config.yml --output-root generated

# Run several configs as one queue (see "Batch Runs")
python3 tools/export.py --batch batch.yml --jobs 2 --continue-on-error
# Check the environment (FreeCAD, lib3mf, slicers, config) without exporting
python3 tools/export.py --doctor
python3 tools/export.py --doctor --json --config path/to/config.yml
# List the bodies, pages, spreadsheets and assemblies of a document (see "Inspect a Document")
python3 tools/export.py --inspect path/to/part.FCStd
# Package existing outputs for a manual Printables upload (see "Printables Upload Package")
python3 tools/export.py path/to/config.yml --printables

# Show help
python3 tools/export.py --help
```

### Available Options

| Option | Short | Description |
|--------|-------|-------------|
| `--config PATH` | `-c PATH` | Specify YAML config file path |
| `--verbose` | `-v` | Enable debug logging output |
| `--dry-run` | | Validate config and check all configured names in the source documents, without export |
| `--slicer-dry-run` | | Build slicer commands but skip slicer execution |
| `--name NAME` | `-n NAME` | Export only the item with this name (from multi-item config) |
| `--list-exports` | | Print available export item names and exit |
| `--gui-only` | | Run GUI tasks only (screenshots/TechDraw), skip 3MF export |
| `--screenshots-only` | | Run screenshot tasks only, skip 3MF and TechDraw |
| `--gui-session MODE` | | GUI batching mode: `item` (default) or `run` (shared GUI session for all queued GUI jobs) |
| `--output-root PATH` | | Override base output directory for generated files |
| `--batch FILE` | | Run every job in a batch YAML file (see "Batch Runs") |
| `--jobs N` | `-j N` | Batch mode: run up to N jobs in parallel (default: 1) |
| `--continue-on-error` | | Batch mode: keep running remaining jobs after a job fails |
| `--doctor` | | Check the environment and exit (no export). See [Diagnosing setup issues](#diagnosing-setup-issues) |
| `--inspect FILE` | | List the names in a `.FCStd` file that a config can use, without export. See [Inspect a Document](#inspect-a-document) |
| `--json` | | With `--doctor` or `--inspect`: print the result as JSON |
| `--printables` | | Build the Printables upload package from existing outputs, skip export |
| `--help` | `-h` | Show usage information |

**GUI session modes**:
- `item` (default): runs the GUI tasks of each export item when the export processes that item.
- `run`: queues the GUI tasks and runs them in one shared FreeCAD GUI session after all other export steps.

To run a full export with the test config of this repository:

```bash
make export
```

To remove the generated files from `test_output/`:

```bash
make clean
```

With `just`:

```bash
just export
just export-list
just export-item <name>
just gcode-bounds test_output/gcode/<file>.gcode
```

### Inspect a Document

`--inspect` lists the objects of one `.FCStd` file that a config can name. It needs no config and no FreeCAD GUI. It
writes no file except `fc_export.log`. A relative path resolves against the current directory.

```bash
freecad-export --inspect examples/example.FCStd
freecad-export --inspect examples/example.FCStd --json
```

The text output has one line per object, as `Label (Name)`. This is a part of it:

```text
Objects with a shape (bodies, screenshots.bodies), bounding box in mm:
  Cube (Body): PartDesign::Body, X 94.00 to 144.00, Y 0.00 to 50.00, Z 0.00 to 50.00
  Sphere (Body001): PartDesign::Body, X -50.00 to 50.00, Y -50.00 to 50.00, Z -50.00 to 50.00

TechDraw pages (techdraw.pages):
  My Drawing (Page)

Ambiguous body names (the Name of one object, the Label of another):
  'Sphere': uses Sphere001 (Sphere), not Sphere (Body001)
```

- The bounding box is the one that the [plate check](#2-export-with-orientation) uses for a body without
  `rotation` and `position`.
- The list has no sketches, points, axes, origin planes or datum planes, because the export cannot write them.
- `ExportTo3MF`, `ExportCount` and `ExportRotation` are shown if the object has them.
- An ambiguous name is the Name of one object and the Label of another. The export uses the object with that Name.
  To export the other object, use its Name.

With `--json`, stdout is one JSON object. Log lines go to stderr.

| Key | Content |
|-----|---------|
| `file` | Absolute path of the document |
| `units` | `length` is `mm`, `angle` is `deg` |
| `objects` | Objects with a shape: `name`, `label`, `type_id`, `bounding_box` (`min` and `max` as `[x, y, z]`). If set: `ExportTo3MF`, `ExportCount`, `ExportRotation` (`axis` and `angle`, as in `rotation` of the config) |
| `techdraw_pages`, `spreadsheets`, `assemblies` | `name` and `label` of each object |
| `ambiguous` | `identifier`, `exported` (the object that the export uses) and `others` (the objects with that Label) |

If the file is missing or corrupt, the command logs the error, prints nothing on stdout and exits 1.

### Compare FreeCAD Files

`freecad-diff` shows FreeCAD files and their changes as text. It needs no FreeCAD and no config, and it changes no
`.FCStd` file.

```bash
freecad-diff Old.FCStd New.FCStd   # compare two files
freecad-diff --base main           # compare the .FCStd files of HEAD with the point where it left main
freecad-diff Quad.FCStd            # print one file as text
freecad-diff --setup-git --global  # make "git diff" readable in all repositories
```

The comparison has one block per changed object, with its name, type and label:

```text
=== Moxon.FCStd
Objects: 2 changed, 0 added, 0 removed.

  [Pocket014] PartDesign::Pocket "FrontPipeHole"
- Length := <<Parameters>>.PipeHoleDepth - <<Parameters>>.PipeHexDepth
+ Length := <<Parameters>>.PipeHoleDepth

  [Sketch004] Sketcher::SketchObject "BodyCompartmentSketch"
- constraint Diameter = 15.7 on 2 := <<Connector>>.diameter
+ constraint Diameter = 9.2 on 2 := <<Connector>>.diameter
  moved geometry: 2, 4
```

- `=` shows a value and `:=` an expression. If a property has an expression, only the expression is shown.
- `on 2` names the geometry of the sketch, counted from 0. `moved geometry` lists the geometry that followed a changed
  constraint.
- `--markdown` writes the comparison as Markdown.

The output leaves out data that changes without an edit: computed shapes, internal ids, differences below 0.000001 and
the directories of files. A drawing symbol (SVG) and an imported shape are shown as `#` and a short hash, so you see that
they changed, but not how. The output does not contain colours and other view settings. In a repository with Git LFS,
`--base` cannot read the files.

To use the tool from git, select one of these setups:

- `freecad-diff --setup-git --global`: for all repositories on your computer. Run it once. It changes your git config and
  your git attributes file, and no repository.
- `freecad-diff --setup-git`: for one repository. It adds a line to `.gitattributes`. Commit this file. It also sets the
  diff driver `freecad` in the git config of the clone. Git does not share this setting, so run the command in each clone.

Run the command again if you move `freecad_tools`. If the `.gitattributes` of a repository marks `.FCStd` files as
`binary`, use the setup for one repository, because that file has priority.

After that, `git diff`, `git show` and `git log -p` show the text for `.FCStd` files. Capital and small letters in the
extension make no difference. GitHub does not use diff drivers. For pull requests,
use [`reusable-diff-freecad.yml`](#reusable-github-workflows-for-consumer-repos).

### Container Image Workflow

`.github/workflows/build-container-image.yml` builds two container images and publishes them to GHCR.
The build runs after CI passes for a push to a branch or a `v*` tag. You can also start it by hand
(`workflow_dispatch`).

| Variant | FreeCAD | Tags |
| --- | --- | --- |
| `freecad` | yes | `freecad-latest` (default branch), `freecad-<branch or tag>`, `freecad-<7-char commit SHA>` |
| `tools` | no | `latest` (default branch), `tools-<branch or tag>`, `tools-<7-char commit SHA>` |

Examples: `freecad-main`, `freecad-v0.10.0`, `tools-main`. The images are built for `linux/amd64` only.

Use the `freecad` image for exports. The reusable workflows run it like this:

```bash
docker run -d --rm --name freecad-tools-export -v "$PWD:/project" ghcr.io/ebirn/freecad_tools:freecad-latest
docker exec --user abc --workdir /project freecad-tools-export \
  /freecad_tools/export.sh --config /project/.freecad_tools/config.yml --gui-session run --dry-run
docker stop freecad-tools-export
```

Remove `--dry-run` to write the files. On a Linux host the container user `abc` needs write access
to the output directory: the workflow runs `chown -R abc:abc` on it first.

The `tools` image has no FreeCAD: every export command, `--dry-run` included, exits with 1 in it.

### Reusable GitHub Workflows (for Consumer Repos)

`freecad_tools` publishes three reusable workflows that a FreeCAD project repository calls with `uses:`:

- `.github/workflows/reusable-build-3mf-artifacts.yml`: runs the export in the `freecad` container
  image and uploads the generated files as the artifact `freecad-tools-artifacts`.
- `.github/workflows/reusable-publish-release.yml`: checks `bundle_paths`, runs the export with the
  build workflow, and publishes a GitHub release. `is_rolling_release: true` gives the rolling
  release `nightly`. `false` gives a versioned release.
- `.github/workflows/reusable-diff-freecad.yml`: shows the changes of the `.FCStd` files of a pull request (see
  [Compare FreeCAD Files](#compare-freecad-files)) in the job summary and in one pull request comment. Each push
  updates the comment.

The workflows use only files of the calling repository. You need no other repository and no local copy of
`freecad_tools`.

#### Caller workflows to copy

Copy these files to `.github/workflows/` in your repository. Change only the project name and the paths.

| File | Trigger | Calls | Permissions |
| --- | --- | --- | --- |
| [`examples/workflows/ci.yml`](examples/workflows/ci.yml) | push to `main`, pull request, by hand | `reusable-build-3mf-artifacts.yml` with `dry_run: true` | `contents: read` |
| [`examples/workflows/diff.yml`](examples/workflows/diff.yml) | pull request | `reusable-diff-freecad.yml` | `contents: read`, `pull-requests: write` |
| [`examples/workflows/nightly.yml`](examples/workflows/nightly.yml) | every night, by hand | `reusable-publish-release.yml` with `is_rolling_release: true` | `contents: write`, `actions: read` |
| [`examples/workflows/tag.yml`](examples/workflows/tag.yml) | push of a `v*` tag, by hand with `release_tag` | `reusable-publish-release.yml` with `is_rolling_release: false` | `contents: write`, `actions: read` |

- Use `diff.yml` to see the changes of the FreeCAD files in each pull request. It needs no config. It uses
  `@main`, because `v0.10.0` does not have this workflow.
- Use `ci.yml` to check every change: the dry run checks the config and that the source files exist.
  It writes no files.
- Use `nightly.yml` for a download of the latest state. Each run replaces the assets of the release `nightly`.
- Use `tag.yml` for versions. Push a tag (`git tag v1.0.0 && git push origin v1.0.0`) or start it
  by hand with the tag name.

The publish job writes the release and downloads the artifact of the export job. For this it needs
`contents: write` and `actions: read`. Without a `permissions:` block the job gets the default
permissions of the repository, which are often read-only.

A minimal `.freecad_tools/config.yml` for a repository with `example.FCStd` (a copy of
[`examples/example.FCStd`](examples/example.FCStd)) in the root:

```yaml
export:
  - name: example
    source: example.FCStd
    body_source: config
    bodies:
      - Body
      - Body001
    output: prints/example.3mf
```

With this config the callers need these changes: `MyProject.FCStd` becomes `example.FCStd`, and the
repository needs a `README.md`.

#### Inputs of `reusable-build-3mf-artifacts.yml`

| Input | Default | Meaning |
| --- | --- | --- |
| `config_path` | `.freecad_tools/config.yml` | Export config, relative to `project_root`. |
| `export_name` | `""` | Export only this `export[].name` (`--name`). Empty: all items. |
| `project_root` | `.` | Directory in the repository where the export runs. |
| `gui_session` | `item` | `item`: one GUI session per export item. `run`: one GUI session for the full run. |
| `dry_run` | `true` | `true`: check the config only (`--dry-run --slicer-dry-run`), write no files, upload no artifact. Set `false` to export. |
| `artifact_glob` | `prints/**` | Files to upload as the artifact `freecad-tools-artifacts`. |
| `container_image` | `""` | Image that runs the export. Empty: the reference of the workflow selects it. See [Pinning](#pinning). |
| `workflow_ref` | `""` | Only for `reusable-publish-release.yml`, which passes its own reference here. Do not set it. |
| `runner` | `ubuntu-latest` | Runner label. |
| `output_root` | `""` | `--output-root` for the export. Empty: the config or the project root decides. |
| `techdraw_timeout` | `300` | TechDraw timeout in seconds (`FREECAD_TOOLS_TECHDRAW_TIMEOUT`). |

#### Inputs of `reusable-publish-release.yml`

| Input | Default | Meaning |
| --- | --- | --- |
| `config_path` | `.freecad_tools/config.yml` | Export config, relative to `project_root`. |
| `project_root` | `.` | Directory in the repository where the export runs. |
| `gui_session` | `run` | GUI session mode of the export (`item` or `run`). |
| `dry_run` | `false` | `true`: check `bundle_paths` and the export config only. Creates or changes no tag, release or asset. |
| `runner` | `ubuntu-latest` | Runner label. |
| `container_image` | `""` | Image that runs the export. Empty: the reference of the workflow selects it. See [Pinning](#pinning). |
| `output_root` | `generated` | Output root of the export. All of it goes into the artifact. |
| `techdraw_timeout` | `300` | TechDraw timeout in seconds. |
| `is_rolling_release` | `false` | `true`: release `nightly`, updated in place on each run. `false`: versioned release. |
| `release_tag` | `""` | Tag of a versioned release. Empty: the pushed tag. A run that is not a tag push then fails. Ignored when `is_rolling_release` is `true`. |
| `bundle_name` | `demo-artifacts` | File name of the assets: `<bundle_name>.tar.gz` and `.zip`. A versioned release adds `-<tag>`. |
| `bundle_paths` | `README.md .freecad_tools/config.yml example.FCStd .github/workflows` | Space-separated repository files or directories in the bundle. Each must exist, or the run fails. The checksums in the release notes cover every file in them. The default suits only the demo project: set your own. |
| `generated_paths` | `generated` | Space-separated paths of generated files in the bundle, relative to `output_root`. Missing paths are skipped. A path that also exists in the repository is taken from the repository. The default `generated` takes the full export output. |
| `asset_paths` | `""` | Glob patterns of files to attach to the release as separate assets, next to the two archives. See the notes below. |

Notes on `bundle_paths`, `generated_paths` and `asset_paths`:

- The checksums in the release notes cover every file in `bundle_paths`. The workflow sorts the files of a
  listed directory.
- `asset_paths` takes glob patterns separated by spaces or newlines, relative to the repository root, for
  example `asset_paths: prints/*.3mf docs/*.csv docs/*.pdf`. Patterns can match generated files (from
  `generated_paths`) and committed files. If a pattern matches no file, the job fails before the release changes.
- Release assets have no folders. GitHub replaces special characters in asset names (a space becomes `.`).
  If two selected files, or a file and an archive, get the same asset name, the job fails before the release
  changes. The error names both paths.
- Selected files must be regular files inside the repository. A symlink, an absolute pattern or a pattern with
  a `..` component fails the job. A file name that keeps no allowed character (for example only non-ASCII
  letters) fails the job. The job compares asset names without case. `**` is not supported (it acts like `*`).
- On the rolling `nightly` release with `asset_paths` set, the job deletes every asset that the run did not
  upload. It does this after all uploads succeeded. This also deletes assets that you added by hand. Versioned
  releases and all other releases keep their assets.
- If the upload fails, the tag and the release notes are already updated. `--clobber` has already deleted the
  old asset of each name that it replaced. So an asset can be missing until the next successful run repairs the
  release. Only the cleanup of old assets is skipped completely.
- If you publish a versioned release again with fewer files, it keeps its older assets. Its notes then list
  fewer assets than the release holds.

#### Inputs of `reusable-diff-freecad.yml`

| Input | Default | Meaning |
| --- | --- | --- |
| `comment` | `true` | `true`: also write the changes as a pull request comment. `false`: only the job summary. |
| `container_image` | `""` | Image that runs the comparison. Empty: the reference of the workflow selects a `tools` image, in the same way as in [Pinning](#pinning). |
| `runner` | `ubuntu-latest` | Runner label. |

The comment needs `pull-requests: write`. If the token does not have it, for example in a pull request from a fork, the
job shows a warning and writes only the job summary. The job fails if the event is not `pull_request`. A long comparison
is cut, and the text says how many lines are missing.

#### Pinning

The examples pin to the release `v0.10.0`. Do not pin to `v0.6.0`: it fails when `bundle_paths` contains a
directory (#57), and the registry has no image for it.

If you do not set `container_image`, the workflow selects the image from its own reference:

| Reference | Image |
| --- | --- |
| `@vX.Y.Z` | `freecad-vX.Y.Z` |
| `@<full commit SHA>` | `freecad-<first 7 characters>` |
| `@main` or another branch | `freecad-latest` |

If you set `container_image`, the workflow uses that image. If the image does not exist, the job fails and names
the image and the reference.

`v0.9.0` and older versions do not select the image: they use `freecad-latest`. With these versions, set
`container_image` to the same version:

```yaml
jobs:
  publish:
    uses: ebirn/freecad_tools/.github/workflows/reusable-publish-release.yml@v0.9.0
    with:
      container_image: ghcr.io/ebirn/freecad_tools:freecad-v0.9.0
      # other inputs as in examples/workflows/nightly.yml
```

Select the reference by how you want to get new versions:

- `@vX.Y.Z`: the version changes only when you edit the workflow. A tool such as Dependabot can open a pull
  request for each new version.
- `@main`: the workflow and the image change with every push to `main`, also with unreleased changes.

An image exists only if CI passed and the image build ran for that tag or commit. The registry
keeps the image of a commit without a Git tag for about one day. Look the image up in the
[package list](https://github.com/ebirn/freecad_tools/pkgs/container/freecad_tools) before you pin.
On 2026-12-30 there were images for `v0.7.0`, `v0.8.0` to `v0.8.2`, `v0.9.0` and `v0.10.0`. There is none for
`v0.6.0`, and the images of `v0.5.0` cannot be pulled: parts of them are deleted.

### Publishing Runbooks (Operator Guide)

These checklists are for operators of consumer repositories that use the reusable workflows.

#### Who Does What

- **Contributor**: changes the CAD files, documents and config, and opens pull requests.
- **Operator**: runs the publishing workflows, reviews their output, and manages releases and tags.

#### Nightly Release Runbook

Use this runbook for a rolling bundle of the latest state, for tests and downloads.

1. Make sure that your consumer repository calls the current workflow reference:
   - `ebirn/freecad_tools/.github/workflows/reusable-publish-release.yml@<ref>` with `is_rolling_release: true`
2. Make sure that every path in `bundle_paths` exists in your repository.
3. After a config change, start the workflow once by hand (`workflow_dispatch`).
4. Check that these jobs complete:
   - `validate-release-readiness`
   - `validate-export-config / build-3mf-artifacts`
   - `publish-release`
5. Open the `nightly` release and check that:
   - the assets `<bundle>.tar.gz` and `<bundle>.zip` exist
   - the notes contain the checksum block
   - the `nightly` tag points to the commit that the run built (each run moves it)
   - the release is a prerelease. GitHub never shows it as "Latest", so `/releases/latest` links do not
     find it.
6. If GitHub rejects the tag move, the log shows the GitHub message. Possible causes are a tag ruleset or a
   protected tag, an immutable release, a token without `contents: write`, or commits that change
   `.github/workflows`. Delete the release and the tag once (`gh release delete nightly --cleanup-tag --yes`).
   Then run the workflow again.

#### Tagged Release Runbook

Use this runbook for versioned releases that you can reproduce.

1. Make sure that your repository calls the current workflow reference:
   - `ebirn/freecad_tools/.github/workflows/reusable-publish-release.yml@<ref>` with `is_rolling_release: false`
2. Check `bundle_paths` and the generated directories that you expect.
3. Push a `v*` tag, or start the workflow by hand with `release_tag`.
4. Check that these jobs complete:
   - `validate-release-readiness`
   - `validate-export-config / build-3mf-artifacts`
   - `publish-release`
5. Check that the GitHub release for the tag exists and has:
   - release notes
   - the `.tar.gz` and `.zip` assets
   - a checksum section in the notes

#### Troubleshooting Quick Guide

- **Missing required bundle path**
  - Symptom: the readiness job fails before the export.
  - Fix: correct `bundle_paths`, or commit the missing files.

- **Artifact download fails in the publish job**
  - Symptom: `gh run download` fails for `freecad-tools-artifacts`.
  - Fix: read the log of the `validate-export-config` job and fix the export or container errors first.

- **Container or export fails**
  - Symptom: `build-3mf-artifacts` fails during the container run.
  - Fix: check `config_path`, `project_root` and the export config. Run with `dry_run: true` first.

- **Release contents are not as expected**
  - Symptom: documents or prints are missing in the archive.
  - Fix: make sure that `generated_paths` matches the directories that the export writes.

- **Reference drift**
  - Symptom: the behaviour changed after an update of the upstream workflow.
  - Fix: use a fixed version instead of `@main` (see [Pinning](#pinning)).

- **Cannot pull the container image**
  - Symptom: `build-3mf-artifacts` fails in the step "Pull container image" and names the image and the reference.
  - Fix: use a reference that has an image, or set `container_image` (see [Pinning](#pinning)).

#### Fresh-User Trial Checklist

Use this checklist to test the documents and workflows as a new operator:

1. Start from a new clone of the consumer repository.
2. Follow only the runbook instructions in this README.
3. Start the nightly workflow by hand.
4. Start the tagged workflow by hand with a test tag name.
5. Check the release assets and notes. Use only what the README says.
6. Write down each step that is not clear, and update the README.

#### Fresh-User Trial Report (Latest)

Date of the last trial: `2026-05-09`

Target repository of the trial:
- `ebirn/freecad_release_demo`

Workflow runs of the trial:
- Nightly (candidate branch): `https://github.com/ebirn/freecad_release_demo/actions/runs/25598613599`
- Tagged (candidate branch): `https://github.com/ebirn/freecad_release_demo/actions/runs/25598663410`
- Nightly (post-merge `@main` baseline): `https://github.com/ebirn/freecad_release_demo/actions/runs/25599105399`
- Tagged (post-merge `@main` baseline): `https://github.com/ebirn/freecad_release_demo/actions/runs/25599105988`

Result:
- All workflow jobs completed.
- The workflows generated the release assets and notes as expected.
- The caller repositories needed no script from `freecad_tools`.

#### Wiki Runbook Outline (Copy to Wiki)

Proposed wiki pages for the publishing documentation for operators:

1. **Nightly Publishing Runbook**
   - Purpose and when to use nightly
   - Required repo files and workflow inputs
   - Manual dispatch steps
   - Verification checklist (assets/checksums)
   - Common failures and quick fixes

2. **Tagged Release Runbook**
   - Version/tag naming guidance
   - Trigger methods (tag push vs manual `release_tag`)
   - Verification checklist (release page assets/notes)
   - Rollback/update procedure for incorrect tags

3. **Reusable Workflow Upgrade Playbook**
   - How to test candidate `freecad_tools` branches in demo harness
   - Required validation runs before merge
   - Post-merge switch back to `@main`
   - Pinning policy for stable consumer repos (tag/SHA)

### Output Root Override

The output root moves all generated files (3MF, TechDraw PDFs, screenshots, BOM CSV, slicer G-code) to
another directory. You do not change the paths in each export item.

Set the output root in one of these ways:
- CLI: `--output-root PATH`
- Environment: `FREECAD_TOOLS_OUTPUT_ROOT`
- Config: top-level `output_root: PATH`

If you set more than one, this order applies (first wins):
1. `--output-root`
2. `FREECAD_TOOLS_OUTPUT_ROOT`
3. `output_root` in YAML config
4. Project root (default)

Example:

```yaml
output_root: generated

export:
  - name: Demo
    source: example.FCStd
    output: prints/demo.3mf
    techdraw_source: all
    techdraw:
      output_dir: docs
    screenshot_source: export
    screenshots:
      enabled: true
      output_dir: docs/images
    bom:
      output: docs/bom.csv
```

With this config, the export writes these files below `generated/`:
- `generated/prints/demo.3mf`
- `generated/docs/Demo.pdf`
- `generated/docs/images/...`
- `generated/docs/bom.csv`

The output root applies to every relative output path (`output`, `techdraw.output_dir`,
`screenshots.output_dir`, `bom.output`, `slicer.output_dir`): to paths you set, to each entry of a `bom` list,
and to the defaults of paths you leave out. Absolute paths stay as they are. The output root does not change
`source`: the export resolves it from the project or config location. Slicer G-code without
`slicer.output_dir` goes next to the 3MF file. The defaults, relative to the output root:

| Output | Default |
| --- | --- |
| 3MF (`output`) | `prints/<name>.3mf` |
| TechDraw PDF (`techdraw.output_dir`) | `docs/<name>.pdf` |
| BOM CSV (`bom.output`) | `docs/<name>_bom.csv` |
| Screenshots (`screenshots.output_dir`) | `prints/images/` |

### Batch Runs

A batch runs several export configs as one queue. The configs can come from different projects. Each job
runs `export.py` in its own subprocess, the same as a separate manual run:

```yaml
# batch.yml - relative paths resolve against this file's directory
jobs:
  - config: project_a/.freecad_tools/config.yml
    output_root: generated/a        # optional, same as --output-root
  - config: project_b/export_config.yml
```

```bash
python3 tools/export.py --batch batch.yml                      # sequential, stop at first failure
python3 tools/export.py --batch batch.yml --continue-on-error  # run all jobs
python3 tools/export.py --batch batch.yml -j 2                 # up to 2 jobs in parallel
```

- Each job runs in its project root: the parent of `.freecad_tools/`, else the folder of the config.
  Relative paths in the config (`source:`, `output:` and other paths) resolve there, not against the folder
  of the batch file. The batch expands `~` in `config` and `output_root`.
- `--dry-run`, `--slicer-dry-run` and `-v` apply to every job. With `--batch`, these are errors: `--name`,
  `--list-exports`, `--output-root`, `--gui-only`, `--screenshots-only` and a config argument. Set `config`
  and `output_root` per job instead. Without `--batch`, `--jobs` and `--continue-on-error` are errors.
- Each job logs its status and its duration. The status is `pending`, `running`, `success`, `failed`, or
  `skipped` after an earlier failure. A summary of all jobs follows at the end.
- The exit code is `1` if any job failed, else `0`. After Ctrl-C, no new job starts and the running jobs
  end. Then the batch prints the summary and exits with `130`.
- With `--jobs` greater than 1, the output of the jobs is interleaved. Jobs with the same project root
  share its `fc_export.log`. Jobs that run in parallel must not write the same output files.
- A job has no timeout.

### Printables Upload Package

Printables.com has no public upload API. `--printables` prepares a manual upload from outputs that
already exist, so run the export first. `--printables` does not run FreeCAD.

```yaml
printables:
  title: Moxon Antenna Holder        # required; also names the package
  summary: Holder for a 2m Moxon     # any other keys are copied to the metadata JSON as-is
  tags: [antenna, ham-radio]
  license: CC-BY-4.0
  description: INSTRUCTIONS.md       # optional; relative to the project root
  files:                             # required glob patterns, relative to the output root
    - prints/*.3mf
    - docs/*.pdf
    - docs/bom.csv
    - docs/images/*.png
  output_dir: printables             # optional (default: printables), relative to the output root
```

```bash
python3 tools/export.py .freecad_tools/config.yml               # create the outputs
python3 tools/export.py .freecad_tools/config.yml --printables  # package them
```

Result (under the output root):
- `printables/<title>/files/` - models, PDFs, BOM and other files
- `printables/<title>/images/` - `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`
- `printables/<title>/description.html` and `description.txt` - the description file, converted
- `printables/<title>/printables_metadata.json` - your keys plus the staged `files` and `images` lists
- `printables/<title>.zip` - the same content as one archive

The conversion of the description covers headings (`#` to `###`), `-`/`*` and numbered lists, `**bold**`,
`*italic*`, `` `code` `` and fenced code blocks. It keeps these as plain text: nested lists, tables, links,
images, `####` and deeper headings.

The command fails, and changes nothing on disk, if:
- a pattern matches no files, two files have the same name, or a pattern is absolute or contains `..`
- `output_dir` is absolute, contains `..` or is the output root itself
- `<output_dir>/<title>/` or `<output_dir>/<title>.zip` exists but was not made by this command
  (it only replaces a folder that contains `printables_metadata.json`)
- the section contains `images`, `description_html` or `description_text` (these keys are generated)

The command never collects files under `output_dir`, so a package does not contain an earlier package.
You cannot combine `--printables` with `--dry-run`, `--name`, `--list-exports`, `--gui-only` or
`--screenshots-only`. The pre-commit hook does not run `--printables`.

To upload on printables.com:
1. Click **Upload model**. Drag in the files from `files/` (3MF/STL as model files, PDF and CSV as other files).
2. Drag in the images from `images/`.
3. Open `description.html` in a browser, copy the rendered text and paste it into the description field
   (or paste `description.txt`).
4. Copy the title, summary, tags and license from `printables_metadata.json`, pick a category, and publish.

---

## Body Selection Modes

The `body_source` field selects how the export finds the bodies.

| Mode | Description | Use Case |
|------|-------------|----------|
| `config` | Bodies explicitly listed in config | Full control, reproducible exports |
| `properties` | Bodies marked with `ExportTo3MF` property in FreeCAD | Flexible, visual selection |

### Config Mode: `body_source: config`

The YAML config lists the bodies. Without `body_source`, a `bodies` list selects this mode (see
[Backward Compatibility](#backward-compatibility)).

```yaml
export:
  - name: ExplicitExport
    source: MyDesign.FCStd
    body_source: config      # Required when using explicit bodies list
    bodies:
      - Body1
      - Body2
    output: prints/output.3mf
```

**When to use**:
- Reproducible exports (same bodies every time)
- CI/CD pipelines
- Multiple export configs for same document
- Version-controlled body selection

### Properties Mode: `body_source: properties`

The export selects the bodies by their FreeCAD custom properties. You need no `bodies` list.

```yaml
export:
  - name: PropertyExport
    source: MyDesign.FCStd
    body_source: properties   # No bodies list - use properties
    output: prints/output.3mf
```

**Properties** (the macro `macros/set_export_properties.py` adds them, see
[Setting Properties via Macro](#setting-properties-via-macro)):

| Property | Type | Default | Description |
|----------|------|---------|-------------|
| `ExportTo3MF` | App::PropertyBool | false | Set to `True` to export this body |
| `ExportCount` | App::PropertyInteger | 1 | Number of copies to export |
| `ExportRotation` | App::PropertyRotation | identity | Orientation (axis+angle format) |

The macro puts all three properties in the group `freecad_tools` of the FreeCAD Properties panel.

`ExportRotation` holds an axis and an angle, the same as the config format
`rotation: {axis: [x, y, z], angle: deg}` (see [2. Export with Orientation](#2-export-with-orientation)).
The Properties panel shows the angle in degrees, and the export applies it in degrees.

### Backward Compatibility

If `body_source` is not set, the export selects the mode from the `bodies` list and logs a deprecation
warning:
- **With a `bodies` list**: `config` mode
- **Without a `bodies` list**: `properties` mode

**Migration**: add `body_source: config` or `body_source: properties` to your configs. Then the warning stops.

#### Config Format Compatibility

`tests/test_config_backward_compat.py` checks each format below against its fixture in
`tests/fixtures/legacy_configs/`.

| Format | Status | Since / changed in |
|--------|--------|--------------------|
| `export_config.yml` in the project root | Supported (last discovery fallback) | v0.1.0 |
| `.freecad_tools/export.yml` | Supported (second discovery candidate) | v0.1.0. `.freecad_tools/config.yml` preferred since v0.6.0 |
| `bodies` list without `body_source` | Deprecated: inferred as `config`, warning | v0.3.0 |
| No or empty `bodies` without `body_source` | Deprecated: inferred as `properties`, warning | v0.3.0 |
| Euler rotation `rotation: [x, y, z]` | Supported | v0.1.0 |
| Axis/angle rotation `rotation: {axis: [x, y, z], angle: deg}` | Supported | v0.3.0 |
| `bom:` as a single mapping | Supported | v0.2.0 |
| `bom:` as a list of mappings | Supported | v0.3.0 |
| `generate_variant_configs` `param1_name`/`param1_values` | Removed: generates nothing, prints a message that names the `parameters` list. Every `freecad-export` run fails with a schema error | v0.6.0 |

---

### Setting Properties via Macro

The macro `macros/set_export_properties.py` sets the export properties on bodies.

**GUI Mode** (run from FreeCAD Macro menu):
1. Select the bodies in the 3D view.
2. Run the macro.
3. The macro adds the export properties to all selected bodies and sets `ExportTo3MF=True`.

**CLI Mode**:
```bash
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd \
  /path/to/freecad_tools/macros/set_export_properties.py \
  MyDesign.FCStd Body1 --count 3 --rotation-axis 0 0 1 --rotation-angle 45
```

`--rotation-angle` is in degrees.

**List all objects and their properties**:
```bash
freecadcmd /path/to/freecad_tools/macros/set_export_properties.py MyDesign.FCStd --list
```

---

## Common Use Cases

### 1. Simple Export (Basic)

This config exports two bodies to one 3MF file:

```yaml
export:
  - name: SimpleProject
    source: MyDesign.FCStd
    bodies:
      - Body
      - Body002
    output: prints/SimpleProject.3mf
```

**What happens**:
- The export reads `MyDesign.FCStd`.
- It exports "Body" and "Body002" as mesh objects.
- It writes `prints/SimpleProject.3mf`, which PrusaSlicer opens directly.

---

### 2. Export with Orientation

The config sets the orientation and position of each body, so you do not move parts in the slicer.

**The two rotation formats:**

**Euler Format**:
```yaml
rotation: [0, 0, 45]  # [X, Y, Z] degrees around the fixed document axes: X first, then Y, then Z
```

**Axis+Angle Format** (the format that the FreeCAD Properties panel shows):
```yaml
rotation:
  axis: [0, 0, 1]   # Direction vector (normalized automatically)
  angle: 45        # Degrees around that axis
```

A positive angle turns counter-clockwise. Axis+angle has no Euler order to get wrong and no gimbal lock.
`FreeCAD.Rotation` uses the same format.

**Example with both formats:**

```yaml
export:
  - name: OrientedAntenna
    source: Antenna.FCStd
    bodies:
      # Simple bodies (no rotation)
      - Feed001

      # Euler rotation: 45 degrees around Z-axis
      - body: "Mounting Bracket"
        rotation: [0, 0, 45]

      # Axis+Angle rotation: 90 degrees around X-axis
      - body: "Cable Guide"
        rotation:
          axis: [1, 0, 0]
          angle: 90
        position: [10, 0, 5]  # X, Y, Z in mm
    output: prints/Antenna_Positioned.3mf
```

Every export has the same orientation, and the same body can appear several times with different positions
(see [2. Multiple Copies with Different Orientations](#2-multiple-copies-with-different-orientations)).

**How rotation and position work**:

The export uses the coordinates of the body's own shape: its `Shape` with the body's own Placement. It does
not apply the Placement of an `App::Part` container that holds the body. Then it applies the transform:

1. `rotation` turns the body around the **document origin** (not around the part), using the fixed document
   axes.
2. `position` then moves the body by an offset in mm from its place in the document (not from the origin).

- Euler: `rotation: [X, Y, Z]` - degrees around the document X, Y and Z axes, applied X first, then Y, then Z
  (rotation matrix `Rz · Ry · Rx`)
- Axis+Angle: `rotation: {axis: [x, y, z], angle: deg}` - direction vector through the document origin + angle
- Example Euler: `[45, 0, 0]` = 45° around the document X-axis
- Example Axis+Angle: `{axis: [0, 0, 1], angle: 90}` = 90° around the document Z-axis
- Example position: `[10, 0, 0]` = 10 mm further in +X than the body is in the document

Example for a body that is not at the origin: in `examples/example.FCStd`, the body `Body` (label "Cube") lies
at X 94..144, Y 0..50 in the document.

```yaml
bodies:
  - body: Body
    rotation: [0, 0, 90]     # turns around the origin: now X -50..0, Y 94..144
    position: [160, 0, 0]    # moves by +160 mm in X: now X 110..160, Y 94..144
```

**Print plate check** (optional): with `plate`, the export checks the placed parts before it writes the 3MF
file.

```yaml
export:
  - name: Plate
    source: example.FCStd
    bodies:
      - body: Body
        rotation: [0, 0, 90]
        position: [160, 0, 0]
      - body: Body001
        position: [50, 50, 50]
    plate:
      size: [180, 180]    # usable bed in mm, corner at 0,0
```

- Each part must lie inside the bed in X and Y after rotation and position.
- No two parts may share volume. Parts whose bounding boxes overlap but whose volumes do not (for example
  nested L-shaped parts) pass.
- On a problem, the export fails and writes no 3MF file. The error names the parts and gives the distance
  over the edge or the shared volume. The export reports all problems of an item (plate problems and missing
  bodies) together. A real export stops at the first item that fails. `--dry-run` makes the same checks and
  reports the problems of all items.
- The check also covers `body_source: properties` and repeated bodies (`ExportCount`).
- Not checked: part height, parts above the bed, distance between parts, brim and skirt. Without `plate`,
  nothing is checked.

---

### 3. Export with Metadata

The `metadata` keys go into the 3MF file:

```yaml
export:
  - name: MyProject
    source: MyProject.FCStd
    bodies:
      - Body
    output: prints/MyProject.3mf
    metadata:
      Project: "MyAntenna"
      Version: "2.1"
      Author: "Jane Smith"
      Description: "Optimized for 0.4mm nozzle"
```

**Git metadata** (added when the project is in a git repository):
- `GitCommit`: Commit hash (short form)
- `GitBranch`: Current branch name
- `GitTags`: Any tags on current commit
- `GitRemote`: Repository URL

The names of the 3MF core specification (`Title`, `Designer`, `Description`, `Copyright`, `LicenseTerms`,
`Rating`, `CreationDate`, `ModificationDate`, `Application`) are written without a namespace. All other names
are written in the namespace `https://github.com/ebirn/freecad_tools/3mf/metadata`. A name that lib3mf rejects
(for example an empty name) fails the export, and the error names the key.

**In PrusaSlicer**: open the 3MF file. The metadata appears in the object properties, so you can see which
version of the model is on the print bed.

---

### 4. Multiple Exports at Once

One config can export several designs:

```yaml
export:
  - name: Antenna_Main
    source: Antenna.FCStd
    bodies:
      - MainPart
      - Feed
    output: prints/Antenna_Main.3mf

  - name: Antenna_Bracket
    source: Antenna.FCStd
    bodies:
      - MountingBracket
    output: prints/Antenna_Bracket.3mf

  - name: CableGuide
    source: CableGuide.FCStd
    bodies:
      - Guide
    output: prints/CableGuide.3mf
```

**Result**: three 3MF files, each with metadata and git data.

---

### 5. Export Only Marked Bodies

Mark bodies in FreeCAD, and the export finds them. The macro in
[Setting Properties via Macro](#setting-properties-via-macro) sets the properties for you. To set them by hand:

**In FreeCAD**:
1. Select a body in the tree.
2. Add a custom property:
   - Name: `ExportTo3MF`
   - Type: Boolean
   - Value: `True`
3. Do this for all bodies to export.

**In config** (leave bodies empty). Without `body_source`, this form logs a deprecation warning. Add
`body_source: properties` to stop it (see [Properties Mode](#properties-mode-body_source-properties)).
```yaml
export:
  - name: AutoExport
    source: MyDesign.FCStd
    bodies: []  # Empty = use marked bodies
    output: prints/AutoExport.3mf
```

**Benefits**:
- You do not change the config when you add bodies.
- The custom property shows in FreeCAD which bodies the export takes.

---

### 6. Keep STL Files for Inspection

To inspect the intermediate STL files, keep them:

```yaml
export:
  - name: DebugExport
    source: MyDesign.FCStd
    bodies:
      - Body
    output: prints/MyDesign.3mf
    keep_stl: true
    stl_output_dir: prints/stl
```

**Result**:
- `prints/MyDesign.3mf` - Final 3MF file
- `prints/stl/DebugExport_Body.stl` - Intermediate mesh file

`keep_stl: true` needs `stl_output_dir`. Without it, the export writes the STL files to a temporary folder
and deletes them.

**Use cases**:
- Inspect mesh quality before printing
- Use the meshes in other tools, for example Meshmixer
- Debug export issues

---

### 7. Export TechDraw Pages to PDF

The export writes the TechDraw pages of the document to one PDF file:

```yaml
export:
  - name: Antenna
    source: Antenna.FCStd
    bodies:
      - MainBody
      - Feed001
    output: prints/Antenna.3mf
    techdraw_source: all     # all = every TechDraw page; config = only techdraw.pages
    techdraw:
      output_dir: docs       # Where to save exported files
      format: pdf            # Currently only 'pdf' supported
      instructions: INSTRUCTIONS.md  # Optional: markdown rendered into PDF
```

**How It Works**:
The TechDraw PDF export has two steps:
1. The FreeCAD GUI binary exports each page to a PDF with `TechDrawGui.exportPageAsPdf()`.
2. `tools/techdraw_pdf.py` merges the pages with an optional cover page (metadata, TOC, BOM) and the instructions.

This export needs the FreeCAD GUI binary, not `freecadcmd`. On macOS the binary runs without a window. If
FreeCAD is not in a standard location, set the `FREECAD_GUI_BINARY` environment variable.

**Why use this**:
- The drawings stay in sync with the CAD model.
- You can put the PDF in your documentation.
- The drawings are in version control next to the 3MF file.
- The PDF keeps all annotations, hatching, dimensions and balloons.

---

### 8. Generate Publication Screenshots

The FreeCAD GUI renders screenshots of the bodies, for example for Thingiverse or Printables.

```yaml
export:
  - name: Antenna
    source: Antenna.FCStd
    bodies: [MainBody, Feed001]
    output: prints/Antenna.3mf
    screenshot_source: export   # export = the export bodies; config = screenshots.bodies
    screenshots:
      enabled: true
      output_dir: docs/images/
      views: [isometric, front, top]
      resolution: [1920, 1080]
      format: png
      composite: true
```

Notes:
- Screenshots need the FreeCAD GUI binary, not `freecadcmd`.
- If a screenshot fails, the rest of the export continues.
- An assembly as a whole cannot be a body of a screenshot: the run reports an error. Name the bodies or the links in
  the assembly.

---

### 9. Generate Bill of Materials (BOM)

The export writes a parts list of the document to a CSV file:

```yaml
export:
  - name: Antenna
    source: Antenna.FCStd
    bodies:
      - MainBody
      - Feed001
    output: prints/Antenna.3mf
    bom:
      source: auto          # auto/assembly/spreadsheet/parts
      output: docs/Antenna_BOM.csv
      fields:               # Optional custom fields
        - material
        - vendor
        - price
```

The export writes the CSV for every item with `bom:`. The CSV needs no `techdraw:` entry and does not start
the FreeCAD GUI. With `techdraw:`, the PDF also contains the BOM (the last one of a `bom` list).
`--screenshots-only` writes no BOM. Without `output`, the CSV goes to `docs/<name>_bom.csv`. `output_root`
applies to every BOM path (see [Output Root Override](#output-root-override)).

**BOM Sources** (`source: auto` tries them in this order):

1. **`assembly`** - the native Assembly workbench of FreeCAD 1.0+
   - Reads the assembly tree and counts duplicates
   - Gives the most detail

2. **`spreadsheet`** - FreeCAD Spreadsheet workbench
   - Reads the cells of the "BOM" spreadsheet
   - Good for part lists that you write by hand

3. **`parts`** - fallback to Part/Body objects
   - Lists all Part and Body objects in the document
   - Gives the least detail

**Custom Spreadsheet Name**:
```yaml
bom:
  source: spreadsheet
  spreadsheet_name: "ComponentList"  # If not named "BOM"
  output: docs/parts.csv
```

**Spreadsheet layout**: use a sheet to list bought parts, such as tubing, wire or screws, next to the
printed parts. Example sheet named `BOM`:

| | A | B | C | D |
| --- | --- | --- | --- | --- |
| 1 | Part | Quantity | Length (mm) | Material |
| 2 | Boom front piece | 1 | 199 | PVC square tube 15.5 x 15.5 x 1.5 mm |
| 3 | Coax, m | 1.5 | | RG-316 |
| 4 | ClipCross | 4 | | PETG, printed |

- The reader skips row 1. Write column titles there for yourself.
- Column A is the label. A row without a label is skipped.
- Column B is the quantity: a whole or a decimal number (`2` stays `2`). An empty cell gives `1`. Other text,
  such as `as needed`, stays as text, and the log shows a warning with the cell.
- The columns from C onward take the names in `fields`, in that order. The CSV header uses the names as you
  write them in the config. A field without a column stays empty.
- A formula cell gives its computed value. A formula that fails gives an empty value and a warning.

With this config:

```yaml
bom:
  source: spreadsheet
  output: docs/Antenna_BOM.csv
  fields: [Length (mm), Material]
```

the CSV is:

```
label,quantity,Length (mm),Material
Boom front piece,1,199,PVC square tube 15.5 x 15.5 x 1.5 mm
"Coax, m",1.5,,RG-316
ClipCross,4,,"PETG, printed"
```

**What the export writes**:
- A CSV file with the columns of the BOM source:
  - **Assembly**: the columns of the BomObject (for example `Index`, `Name`, `Description`, `File Name`, `Quantity`)
  - **Spreadsheet**: `label`, `quantity`, plus the custom fields from columns C onward (see "Spreadsheet layout")
  - **Parts**: `label`, `quantity`, plus any custom fields
- Example output (assembly source):
  ```
  Index,Name,Description,File Name,Quantity
  1,Bearing 608,8mm Ball Bearing,Bearing.FCStd,4
  2,Housing,Main housing,Housing.FCStd,1
  ```

**Why use this**:
- The bill of materials stays next to the design.
- Custom fields can hold prices and vendors.
- The assembly source counts duplicate parts.
- Spreadsheet programs open the CSV for purchasing.

---

### 10. Bodies from Several Documents

Put bodies from more than one FCStd file into one 3MF file. `documents` lists the other files, each with its
own `bodies` list:

```yaml
export:
  - name: Kit
    source: examples/example.FCStd
    body_source: config
    bodies:
      - Body                              # Cube
    documents:
      - source: examples/example_properties.FCStd
        bodies:
          - Body001                       # Ball
          - body: Body003                 # Angles
            position: [60, 0, 0]
```

- The 3MF file holds the bodies of `source` first, then the bodies of each document in the order of the list.
  A relative `documents[].source` resolves like `source`.
- Each document needs a `bodies` list. A body is a Name or Label, or a mapping with `body`, `rotation` and
  `position`, as in `bodies`. A body can be listed more than once. A document entry has only `source` and
  `bodies`: put `rotation` and `position` on each body.
- `plate` checks the bodies of all documents together. `template`, `metadata`, `keep_stl`, `output_root` and
  the slicer work as for one document.
- TechDraw, screenshots and BOM use the `source` document only.
- The names in `bodies` must be in `source`. A name that only another document has is a missing body.
- The object names in the 3MF come from the body Labels. Two exported bodies with the same Label fail the
  item. Rename one of them in FreeCAD. Other objects with the same Label are no problem.
- The export and `--dry-run` fail with the item name, the document and the body if a document does not exist,
  is corrupt, or is listed twice (also through a symlink), if a body is missing or malformed, or if two
  exported bodies have the same Label.

---

## Full Configuration Reference

### Top-Level Configuration

```yaml
output_root: generated               # Optional: base dir for relative output paths
export:
  - name: Example
    source: example.FCStd
```

For the paths that `output_root` changes, see [Output Root Override](#output-root-override).

### TechDraw and Screenshot Source Selectors

An export item with a `techdraw:` mapping must set `techdraw_source`. An export item with a
`screenshots:` mapping must set `screenshot_source`. Without them, the config validation fails.
`screenshots: true` (short form) needs no `screenshot_source`.

| Key | Value | Effect |
| --- | --- | --- |
| `techdraw_source` | `all` | Export every TechDraw page of the document. `techdraw.pages` is ignored. |
| `techdraw_source` | `config` | Export only the pages in `techdraw.pages` (labels). The list must not be empty. |
| `screenshot_source` | `export` | Screenshot the bodies of the export item (`bodies:` or the `ExportTo3MF` properties). |
| `screenshot_source` | `config` | Screenshot only the bodies in `screenshots.bodies`. The list must not be empty. |

### TechDraw Export Configuration

```yaml
techdraw_source: config             # Required with techdraw: (all or config, see above)
techdraw:                           # Optional: export technical drawings
  pages: ["Drawing1", "Assembly"]   # Page labels; used only with techdraw_source: config
  output_dir: docs                  # Where to save exported files
  format: pdf                       # Currently only 'pdf' supported
  instructions: INSTRUCTIONS.md     # Optional: markdown file to include in PDF report
```

### Screenshot Configuration

```yaml
screenshot_source: export           # Required with a screenshots: mapping (export or config, see above)
screenshots:                        # Optional: generate PNG/JPG screenshots
  enabled: true                     # Default true. false turns it off. Short form: screenshots: true
  output_dir: docs/images           # Where to save images
  views: [isometric, front, top]    # isometric/front/top/right/back/bottom/left
  resolution: [1920, 1080]          # [width, height]
  background: [255, 255, 255, 255]  # RGBA (currently best-effort)
  format: png                       # png or jpg
  composite: true                   # true: all bodies together; false: per-body
```

### BOM Generation Configuration

```yaml
bom:                                # Optional: generate bill of materials
  source: auto                      # Where to get BOM data:
                                    # - 'auto' = try assembly → spreadsheet → parts
                                    # - 'assembly' = only Assembly
                                    # - 'spreadsheet' = only Spreadsheet
                                    # - 'parts' = only Part/Body objects
  assembly: MainAssembly            # (optional) Specific assembly name/label for 'assembly' source
  output: docs/bom.csv              # CSV output file path
  spreadsheet_name: BOM             # (optional) Spreadsheet name if not "BOM"
  fields:                           # (optional) Custom property names to extract
                                    # ('spreadsheet': names for columns C, D, ... in order)
    - material
    - vendor
    - price
    - dimensions
```

### Slicer Configuration (PrusaSlicer / OrcaSlicer)

```yaml
slicer:
  enabled: true
  engine: prusa                    # prusa | orca
  binary: /path/to/slicer          # optional override; auto-detected on macOS/PATH
  output_dir: test_output/gcode    # where generated gcode is written
  output_name: "{name}_{engine}_{date}.gcode"
  run_after_export: true           # optional, default true
  dry_run: false                   # optional per-item slicer dry run

  # Optional: use slicer settings bundle instead of profile triplet
  use_config_bundle: false
  config_bundle: profiles/prusa.ini

  prusa:                           # used when engine=prusa
    printer_profile: "Original Prusa MINI & MINI+ Input Shaper"
    print_profile: "0.20mm STRUCTURAL @MINIIS 0.4 - Flo"
    material_profile: "Generic PLA @MINIIS"
    extra_args: []

  orca:                            # used when engine=orca
    extra_args: []
```

Notes:
- Each slicer uses its own native profiles. The tool does not translate profiles between slicers.
- If the export item sets `template`, you can leave out the profile fields.
- Without `template`, set the profile fields or `use_config_bundle: true`.
- For `engine: prusa` with `template` and without profile fields, the slicer loads its settings from
  `Metadata/Slic3r_PE.config` in the template 3MF, through a temporary `--load` config bundle.
- For `engine: orca` with `template` and without a config bundle, the slicer gets the same template config
  through `--load-settings`.
- Prusa binary G-code can be other than plain text. To report its XY bounds, use `tools/gcode_bounds.py`.

**Multiple BOMs from Different Assemblies** (see [BOM Generation Configuration](#bom-generation-configuration)):
```yaml
bom:
  - assembly: MainAssembly
    output: docs/main_bom.csv
  - assembly: SubAssembly
    output: docs/sub_bom.csv
```

### Complete Export Item with All Features

```yaml
export:
  - name: CompleteProject
    source: CompleteProject.FCStd

    # 3MF export
    bodies:
      - MainAssembly
      - Bracket
    output: prints/Project.3mf
    template: template_print_settings.3mf
    keep_stl: false

    # Technical drawings
    techdraw_source: all          # All TechDraw pages
    techdraw:
      output_dir: docs
      format: pdf
      instructions: INSTRUCTIONS.md

    # Screenshots for publication
    screenshot_source: export     # Screenshot the export bodies
    screenshots:
      enabled: true
      output_dir: docs/images
      views: [isometric, front]

    # Bill of materials
    bom:
      source: auto                # Auto-detect from assembly
      output: docs/bom.csv
      fields:
        - material
        - vendor
        - stock_code

    # Metadata
    metadata:
      Project: "CompleteProject"
      Version: "2.0"
      Author: "Engineering Team"
```

---

### Config File Location

If you do not give a config file, the export uses the first of these files that exists:
1. `.freecad_tools/config.yml` (per-project unified config)
2. `.freecad_tools/export.yml` (legacy per-project export config)
3. `export_config.yml` (legacy config in current directory)

```
MyProject/
├── .freecad_tools/
│   └── config.yml          # ← Your config goes here
└── MyProject.FCStd
```

Use `examples/config.yml` as the starter template.

The legacy location:
```
MyProject/
├── export_config.yml       # ← Alternative location
└── MyProject.FCStd
```

### Configuration Schema

The JSON Schema `tools/config.schema.json` (draft 2020-12) describes this file. Every `freecad-export` run
that uses the config validates it against the schema before FreeCAD starts. Only `--doctor` does not. If the
config has errors, the run writes nothing and exits with 1. It reports each problem with its location, for example
`Config schema error: export[0].bodies[2].rotation: 'angle' is a required property`.

Unknown keys are errors at the top level and in export items, with all their nested sections:
`Config schema error: export[0].plat: unknown key (allowed: name, source, ...)`. Keys that start with `x-` are
allowed there (for example `x-defaults: &defaults` for YAML anchors). `metadata`, `printables` and the macro
sections can contain other keys. YAML reads a bare `on:` or `yes:` as `True`, so the error names the key `True`.

`rotation` and `position` values must be numbers without quotes. `position` needs three values, and the `axis`
must not be `[0, 0, 0]`.

The [Git hooks](#1-automatic-exports-with-git-hooks) make the same check, if the `python3` on your `PATH` has
`jsonschema`. Without it, they log `Config schema check skipped` and continue.

For completion and validation in an editor (VS Code with the YAML extension, or any yaml-language-server
client), add this first line to `.freecad_tools/config.yml`:

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/ebirn/freecad_tools/main/tools/config.schema.json
```

A top-level `$schema: <url>` key also works. To pin a version, replace `main` with a release tag that has the
schema.

The keys of an export item for the 3MF export:

```yaml
export:
  - name: ExportName                      # Required: used for output filename
    source: MyProject.FCStd                # Required: FreeCAD file path

    # Bodies to export (see options below)
    bodies:                               # Can be:
      - Body                              #   - Simple strings
      - body: "Body2"                     #   - Objects with transforms
        rotation: [0, 0, 45]
        position: [10, 0, 0]
    # OR leave empty to use marked bodies:
    # bodies: []

    # Bodies from other FCStd files, in the same 3MF (optional, see "Bodies from Several Documents")
    documents:
      - source: OtherPart.FCStd           # Required: FreeCAD file path
        bodies: [Lid]                     # Required: at least one body, same format as bodies

    # Output location (optional, defaults to prints/{name}.3mf)
    output: prints/MyExport.3mf

    # Print plate check (optional): fail if a part is off the bed in X/Y or two parts share volume
    plate:
      size: [180, 180]                    # usable bed in mm, corner at 0,0

    # Preserve printer settings from template (optional)
    template: template_print_settings.3mf

    # Keep intermediate STL files (optional, default: false)
    keep_stl: false
    stl_output_dir: prints/stl

    # Embed metadata in 3MF (optional)
    metadata:
      Project: "MyProject"
      Version: "1.0"
      Author: "Your Name"
      Description: "Custom description"
      # Git metadata auto-added if available
```

---

## Advanced Features

### 1. Automatic Exports with Git Hooks

A pre-push hook runs the export when you push to git.

The hook has `language: script`: it runs `hooks/freecad-export` with the `python3` on your `PATH`, not in a
pre-commit environment. It needs:

- FreeCAD installed locally (`freecadcmd` in a standard location or on `PATH`).
- PyYAML, `jsonschema` and `lib3mf` for that `python3` (`pip install PyYAML jsonschema lib3mf==2.5.0`).
- For TechDraw PDFs also `reportlab` and `pypdf` for that `python3`.

```bash
cd MyProject

# Copy hook config
cp /path/to/freecad_tools/examples/pre-commit-config.yaml.example .pre-commit-config.yaml

# Install pre-commit
pip install pre-commit
pre-commit install --hook-type pre-push

# Now exports happen automatically on git push!
git add .
git commit -m "Update antenna design"
git push  # → Auto-exports to prints/
```

The manual export hook finds the config in the same order as the CLI. A project with the unified
`.freecad_tools/config.yml` needs no legacy `.freecad_tools/export.yml` symlink:

```bash
pre-commit run freecad-export-manual --hook-stage manual
```

To pass an export item name from `just`, Make or a shell script in a consumer repository, call the
installed CLI directly:

```just
export name:
    freecad-export --config .freecad_tools/config.yml --name {{name}}
```

`pre-commit run` accepts no extra arguments for a hook. To pass fixed arguments, set `args:` for the
hook in `.pre-commit-config.yaml`. The hook forwards them to the exporter:

```yaml
      - id: freecad-export-manual
        args: [--config, .freecad_tools/config.yml, --name, Moxon_OE1EBG_round]
```

### 2. Multiple Copies with Different Orientations

The same body can appear several times, each with its own rotation and position:

```yaml
export:
  - name: PrintTray
    source: Cable.FCStd
    bodies:
      # Original position
      - body: "CableGuide"
        position: [0, 0, 0]

      # Copy 1: rotated 90°
      - body: "CableGuide"
        rotation: [0, 0, 90]
        position: [25, 0, 0]

      # Copy 2: rotated 180°
      - body: "CableGuide"
        rotation: [0, 0, 180]
        position: [50, 0, 0]

      # Copy 3: rotated 270°
      - body: "CableGuide"
        rotation: [0, 0, 270]
        position: [75, 0, 0]
    output: prints/Cable_Array.3mf
```

### 3. Generate Parametric Variants

FreeCAD macros create several versions of a design:

1. In FreeCAD, run the macro:
   - `Macros > Execute > generate_variant_configs.py`

2. A dialog asks for:
   - Parameter spreadsheet name
   - Parameter names and values
   - Number of variations

3. The macro writes its settings to `.freecad_tools/config.yml` under `macros.generate_variant_configs`.

4. The next run uses the same settings, so the variants stay the same.

**Using Configuration Files** (skip the dialog):

Write `.freecad_tools/config.yml` by hand:
```yaml
macros:
  generate_variant_configs:
    spreadsheet_label: VariantData
    parameters:
      - name: PipeDiameter
        start: 10.1
        stop: 10.3
        step: 0.1
      - name: HexIndent
        values: [0.3, 0.5, 0.7, 0.9]
      - name: HexLength
        values: [10]

  variant_array_assignment:
    spreadsheet_label: VariantData
    array_label: VariantTestArray
    cleanup_before_assign: true
    cleanup_untagged_copy_groups: true
    enable_link_copy_on_change: true
```

Each macro loads its section from this config. If the section does not exist, the macro shows the dialog.
The old `param1_name` / `param1_values` keys are not supported. Put all variant parameters in the
`parameters` list.

`variant_array_assignment.py` turns on link copy-on-change by default, so each array element can keep its own
selected configuration. The macro tags each `CopyOnChangeGroup` object that it creates with the array name.
`cleanup_untagged_copy_groups` removes old hidden groups without a tag, from earlier macro runs, once.

#### Zero-Setup Macro Workflow

All FreeCAD macros of this project run in the FreeCAD GUI without other setup. They need:
- no virtual environment
- no pip packages
- no setup other than copying the files

**How it works**:
1. Copy the macro file (for example `generate_variant_configs.py`) to your FreeCAD project.
2. Open FreeCAD and load your document.
3. Go to **Macros > Execute macro...** (or Macro menu > your macro).
4. Select the macro and click Execute.
5. The dialog appears, or the macro loads its settings from `.freecad_tools/config.yml`.
6. The macro updates your design with the variants or configurations.

**Why it works**:
- The macros use only the Python packages that FreeCAD includes (PyYAML, PySide, stdlib).
- The macros find the config of your project themselves.
- The macros are tested with the bundled Python of FreeCAD 1.1.1.

**Batch automation**:
To process several documents with scripts, start the macros from the command line:
```bash
freecadcmd -c "exec(open('generate_variant_configs.py').read())"
```

### 4. Engrave Custom Text on Parts (Text Stamp Macro)

The macro `text_stamp.py` engraves text on a part. You choose the font file, the size and the pocket depth.

**Features**:
- **Config**: `.freecad_tools/config.yml` stores all parameters
- **Dialog**: you choose the font, size, depth and text
- **Face selection**: you select the face to engrave
- **Pocket**: the macro creates a pocket feature that engraves the text

**Quick Start** (from FreeCAD GUI):

1. Open your FreeCAD document.
2. Select a body and the face to engrave.
3. Go to **Macros > Execute > text_stamp.py**.
4. A dialog shows these options:
   - **Text to Engrave**: Enter the text to engrave
   - **Font File**: Choose a `.ttf` or `.otf` font file
   - **Size**: Font size in mm (default: 10mm)
   - **Depth**: Pocket depth in mm (default: 1mm)
5. Click **OK**. The macro engraves the text.

**Configuration** (`.freecad_tools/config.yml`):

```yaml
macros:
  text_stamp:
    # Default settings (can be overridden in dialog)
    font: "Arial"
    size: 10
    depth: 1.0
    substitutions:
      project_name: "MyAntenna"
      version: "2.1"
```

**Variable Substitution**: the text in the dialog can contain `{variable}` placeholders. The macro replaces
them before it engraves. These variables always exist: `{date}` (current date, `YYYY-MM-DD`), `{timestamp}`
(current ISO timestamp), `{git_branch}` and `{git_commit}` (short hash). You can add keys under
`macros.text_stamp.substitutions` in the config above. The "Text to Engrave" field shows a hint with the
available variables, and a preview that updates as you type. With the config above, `{project_name} v{version}`
engraves `MyAntenna v2.1`, and `Made {date}` engraves text such as `Made 2026-07-06`. An unknown `{variable}`
stays in the text as it is (`{typo}` stays `{typo}`) and gives no error.

### 5. Template Slicer Settings

Set `template` to keep the slicer settings of a 3MF file:

```yaml
export:
  - name: MyProject
    source: MyProject.FCStd
    bodies: [Body]
    output: prints/MyProject.3mf
    template: template_print_settings.3mf
    metadata:
      Project: "MyProject"
      QualityLevel: "Draft"
```

The export copies the slicer settings of the template into the output 3MF:
`Metadata/Slic3r_PE.config` (PrusaSlicer) and `Metadata/project_settings.config` (OrcaSlicer). It does not copy
parts that refer to the objects of the template, for example `Metadata/Slic3r_PE_model.config` or thumbnails.
It does not copy the 3MF metadata entries of the template, for example the title. The output 3MF contains the
`metadata` of the config and the git metadata.

The export looks for the template at the given path, then in `.freecad_tools/`. If the file does not exist
or cannot be read, the item fails in the export and in `--dry-run`. An item without `template` gets a 3MF without
slicer settings.

**Creating a Template**:
1. Set up your printer settings in PrusaSlicer.
2. Save the project as `template_print_settings.3mf`.
3. Set the `template:` key in the config to this file.
4. Keep one template per printer setup (for example `template_prusa_mk3s.3mf`).

---

## Project Structure

```
freecad_tools/
├── README.md                           # This file (all user documentation)
├── CHANGELOG.md                        # What's new
├── AGENTS.md                           # Agent/developer guide
├── TODO.md                             # Open features & tasks
│
├── tools/                              # Python command-line tools
│   ├── export.py                       # Entry point (user runs this)
│   ├── fc_export.py                    # FreeCAD integration (runs inside FreeCAD)
│   ├── lib3mf_utils.py                 # 3MF creation (runs in venv)
│   ├── freecad_diff.py                 # Text and diffs of FreeCAD files (freecad-diff)
│   ├── git_utils.py                    # Git metadata extraction
│   ├── techdraw_export.py              # TechDraw PDF export (runs in FreeCAD GUI)
│   ├── techdraw_pdf.py                 # PDF merging/cover page (runs in venv)
│   └── bom_utils.py                    # BOM CSV generation utility
│
├── macros/                             # FreeCAD macros
│   ├── macro_helper.py                 # Utilities for macro development
│   ├── generate_variant_configs.py     # Create design variants
│   └── variant_array_assignment.py     # Manage array-based variants
│
├── templates/                          # 3MF templates
│   └── template_print_settings.3mf     # PrusaSlicer settings template
│
├── examples/                           # Sample files
│   ├── example.FCStd                   # Sample FreeCAD document
│   ├── example.3mf                     # Sample output
│   ├── config.yml                      # Unified example config
│   ├── pre-commit-config.yaml.example  # Hook setup template
│   └── workflows/                      # Caller workflows: ci.yml, diff.yml, nightly.yml, tag.yml
│
├── .pre-commit-hooks.yaml              # Hook definitions for projects
├── pyproject.toml                      # Python dependencies
└── uv.lock                             # Locked dependency versions
```

---

## Installation

### Option 1: Install a release with pip

```bash
pip install freecad-tools
```

This installs the `freecad-export` command:

```bash
freecad-export --help
freecad-export path/to/config.yml
```

### Option 2: Clone and install from source

1. **Clone the repository**:
   ```bash
   git clone https://github.com/ebirn/freecad_tools.git
   cd freecad_tools
   ```

2. **Create a virtual environment and install the dependencies**:
   ```bash
   uv sync
   ```

   Or without uv:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e .
   ```

3. **Check the installation**:
   ```bash
   freecad-export --help
   # Or run directly:
   python3 tools/export.py --help
   ```

### System Requirements

- **Python**: 3.10 or higher
- **FreeCAD**: v0.20+ (v1.0+ required for Assembly BOM features)
- **OS**: macOS, Linux, or Windows
- **Dependencies**: PyYAML, lib3mf, pypdf, reportlab, jsonschema (`uv sync` installs them)

---

## Macro Helper API

`macro_helper.py` has functions for macro developers:

### Dialog Configuration
```python
from macro_helper import show_config_dialog

fields = [
    {"name": "param1", "type": "text", "label": "Parameter 1:", "default": "value1"},
    {"name": "count", "type": "number", "label": "Count:", "default": 5}
]
config = show_config_dialog(title="My Configuration", fields=fields)
```

### Object Resolution
```python
from macro_helper import get_object_by_identifier
obj = get_object_by_identifier(doc, "Feed001")  # By Label or Name
```

### Finding Exportable Bodies
```python
from macro_helper import find_exportable_bodies
bodies = find_exportable_bodies(doc)  # Bodies with ExportTo3MF=True
```

`find_exportable_bodies` returns the Labels of the bodies (`PartDesign::Body` and `Part::Feature` objects).
If no body has `ExportTo3MF=True`, it returns the Labels of all bodies of the document.

### Configuration File Management
```python
from macro_helper import load_or_prompt_config
config = load_or_prompt_config(
    config_path=".freecad_tools/my_config.yml",
    dialog_fields=fields,
    dialog_title="My Macro Configuration"
)
# Loads config from file, or shows dialog and saves result
```

### Custom Properties
```python
from macro_helper import get_body_property, set_body_property
export_flag = get_body_property(obj, "ExportTo3MF")
set_body_property(obj, "ExportTo3MF", True, property_type="PropertyBool")
```

---

## Troubleshooting

### Diagnosing setup issues

Run this first. It reads the environment and changes nothing:

```bash
freecad-export --doctor                       # or: python3 tools/export.py --doctor
freecad-export --doctor --config my.yml       # also validate this config
freecad-export --doctor --json                # machine-readable, for CI and agents
```

It checks the Python version, `freecadcmd` (with its FreeCAD version), the FreeCAD GUI binary, `lib3mf`,
the slicers and the config file. Each check prints `ok`, `warn` or `missing`, what it found, and a hint.
The JSON output is a list of objects with `name`, `status`, `detail` and `hint`.

The exit code is 1 if any check is `missing`. Python and `freecadcmd` are always required. With a config,
these are also required:
- the `lib3mf` module
- the GUI binary, if an item uses `techdraw` or `screenshots`
- each enabled slicer, unless it has `dry_run: true` or `run_after_export: false`

Without a config, these checks only give warnings. A missing config is also a warning.

### "FreeCAD not found"

The tool cannot find your FreeCAD installation. Check where FreeCAD is:

**macOS**:
```bash
# Check if FreeCAD.app exists
ls /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
```

**Linux**:
```bash
which freecadcmd
```

**Windows**:
```cmd
where freecadcmd.exe
```

The tool searches in this order:
1. The `FREECAD_CMD` env var.
2. The standard install locations: the macOS app bundle, `/opt/freecad`, `/usr/bin`, `/usr/local/bin`. On
   Windows: `%PROGRAMFILES%\FreeCAD*\bin` and `%LOCALAPPDATA%\Programs\FreeCAD*\bin`.
3. `freecadcmd` on `PATH`.

For an install in another location, set the env vars to the binaries:

```bash
export FREECAD_CMD=/path/to/freecadcmd          # 3MF export
export FREECAD_GUI_BINARY=/path/to/FreeCAD      # TechDraw PDF + screenshots
```

The tool finds slicers on `PATH` or in their default install locations. To use another binary, set
`slicer.binary` in the config.

### "Body not found" error

The error looks like this: `Export item 'X': body 'Y' not found in '<file>'` (or `has no shape`). A body
in `bodies` does not exist in the source document, has no shape, or cannot be exported. An empty body (null
shape) counts as "no shape". The export exits with a non-zero code and writes no 3MF file for that item. It
also removes a 3MF file of that item from an earlier run. The log then lists the available bodies as
`Label (Name)`. `--dry-run` reports every wrong name of all items in one run.

**Solution**: use the Name or the Label from the list of available bodies, or run
[`--inspect`](#inspect-a-document). The export matches the Name first, then the Label. In FreeCAD, select the body in
the tree and read "Label" and "Name" in the Property view.

### "body ... is ambiguous" warning

The configured name is the Name of one object and the Label of another. The export uses the object with that Name.
The warning names both objects as `Label (Name)` and does not change the exit code. To export the other object, use
its Name.

### "bom.spreadsheet_name ... not found" error

A name in `bom.spreadsheet_name`, `bom.assembly`, `techdraw.pages` or `screenshots.bodies` does not exist in the
source document. The export and `--dry-run` log the same error, for example
`Export item 'X': bom.spreadsheet_name 'Y' not found (...) in '<file>'`. The export does not write that output
(see ["configured output(s) not produced"](#configured-outputs-not-produced)). It still writes the 3MF and the
other outputs of the item. With `bom.source: auto`, a wrong name is an error only if no source gives rows.

### "3MF file not created"

Check the export log:

```bash
cat fc_export.log
```

**Common issues**:
- The path of the FreeCAD file is wrong. A corrupt or unreadable `.FCStd` file gives the error
  "corrupt or not a readable FCStd file" or "cannot read (permission denied)".
- A body has no shape (see ["Body not found" error](#body-not-found-error)).
- The output directory is not writable.

### "configured output(s) not produced"

A configured TechDraw PDF, screenshot, BOM CSV or slicer G-code file was not written. The export of the other items
continues, then the run prints "Export Failed", lists each missing output as `<item>: <output> <path>` and
exits non-zero. A TechDraw PDF, screenshot or BOM CSV of that item from an earlier run is removed. The errors above the
list give the cause, for example `GUI export produced no result file. Exit code: -6` (the FreeCAD GUI process
crashed). If one TechDraw page fails, no PDF is written. In `--gui-session run`, the message "no result from
the shared GUI session" means that the shared GUI session ended before it got to that item; run with
`--gui-session item` to isolate the item that ends it. A `techdraw.format` other than `pdf` also fails the
item.

### STL files too large

The mesh quality (tessellation) follows the object size: the tolerance is 0.1% of the largest dimension.
The config has no setting for it. To ask for one, open an issue on GitHub.

---

## Examples

### Real-World Example: Complete Antenna Assembly

```yaml
export:
  - name: Antenna_Complete
    source: Antenna.FCStd

    bodies:
      # Main radiator - centered, no rotation
      - body: "Radiator"
        position: [0, 0, 0]

      # Feed point - centered, rotated for optimal orientation
      - body: "Feed"
        rotation: [45, 0, 0]
        position: [0, 0, 10]

      # Mounting bracket - positioned to side
      - body: "Bracket"
        rotation: [0, 0, 0]
        position: [30, 0, 5]

      # Cable guide - rotated for cable routing
      - body: "CableGuide"
        rotation: [0, 90, 0]
        position: [15, 15, 0]

    output: prints/Antenna_Complete.3mf

    metadata:
      Project: "VHF Antenna"
      Version: "3.2"
      Author: "RF Team"
      Description: "10 element Yagi antenna, optimized for 2m band"
      Material: "PETG"
      Color: "Black"
```

### Git Hook Example

After the setup in [1. Automatic Exports with Git Hooks](#1-automatic-exports-with-git-hooks), each push
runs the export. pre-commit shows the hook by its name:

```bash
$ git push
FreeCAD 3MF Export.......................................................Passed
```

---

## Tips & Best Practices

1. **Use body Labels** in the config
   - Names: "Body", "Body002". FreeCAD generates them, and you cannot change them.
   - Labels: "Feed", "Cover". You choose them, so the config is easier to read.
   - The export matches the Name first, then the Label.

2. **Commit your exports**
   - Keep the printed 3MF files in version control.
   - You can then see which version you printed, and go back to an earlier version.

3. **Use metadata for traceability**
   ```yaml
   metadata:
     Version: "1.2"  # Update with each design change
     Date: "2024-04-25"
     Notes: "First test print successful"
   ```

4. **Test rotations in FreeCAD first**
   - Rotate the body by hand in FreeCAD.
   - Write down the rotation angles.
   - Use them in the config.

5. **Keep a template 3MF**: see [5. Template Slicer Settings](#5-template-slicer-settings).

---

## Testing

The project has unit tests and integration tests.

### Running Tests

**Unit Tests** (no FreeCAD required, fast):
```bash
# Run all unit tests
make test
# or: python3 -m pytest tests/ --ignore=tests/test_fc_export_integration.py

# Run specific test file
python3 -m pytest tests/test_export_config.py -v
```

**Integration Tests** (require FreeCAD):
```bash
# Run integration tests with FreeCAD
make test-integration

# Run a specific integration test
/FreeCAD.app/Contents/Resources/bin/freecadcmd -c "import sys; sys.path.insert(0, 'tests'); sys.path.insert(0, 'tools'); import pytest; pytest.main(['-v', 'tests/test_fc_export_integration.py'])"
```

### Makefile Targets

| Target | Description | Requires FreeCAD |
|--------|-------------|------------------|
| `test` | All unit tests | No |
| `test-unit` | Unit tests only | No |
| `test-integration` | Integration tests only | Yes |
| `test-all` | Unit + integration | Yes |

**Note**: the integration tests run in the Python of FreeCAD (`freecadcmd`) and use real FreeCAD documents.
They mock the lib3mf subprocess calls, so lib3mf must be installed only in your venv, not in the Python of
FreeCAD.

### Coverage Reports

To get an HTML coverage report:

```bash
# Unit tests with HTML coverage report
python3 -m pytest tests/ --ignore=tests/test_fc_export_integration.py --cov=tools --cov-report=html -v

# Open the report in browser
open htmlcov/index.html
```

Git ignores the `htmlcov/` directory.

### Writing New Tests

- Add **unit tests** in `tests/` for pure Python logic (no FreeCAD). `tests/conftest.py` replaces the FreeCAD
  modules with mocks when the tests do not run in the Python of FreeCAD, and has the shared fixtures.
- Add **integration tests** in `tests/test_fc_export_integration.py` for code that needs FreeCAD. Mark each
  test with `@skip_if_no_freecad`, which that file defines (`pytest.mark.skipif` when FreeCAD is only a mock).

### Quality Metrics

After each export, the export logs these quality metrics:

| Metric | Description |
|--------|-------------|
| Vertex Count | Total unique vertices across all meshes |
| Triangle Count | Total triangles across all meshes |
| STL Input Size | Combined size of all input STL files |
| 3MF Output Size | Size of generated 3MF file |
| Per-Body Metrics | Vertex/triangle counts per body (in debug logs) |

After a successful export, the log shows them at INFO level:
```
Quality Metrics: 15420 vertices, 30840 triangles, 123456 bytes STL input, 98765 bytes 3MF output
```

---

## Release Validation

Before you tag a release, run the release readiness checker:

```bash
# Quick summary (JSON)
python3 tools/release_validator.py --summary

# Individual checks
python3 tools/release_validator.py --check version
python3 tools/release_validator.py --check changelog
python3 tools/release_validator.py --check tests
python3 tools/release_validator.py --check all

# Generate checksums for release files
python3 tools/release_validator.py --checksums README.md CHANGELOG.md pyproject.toml
```

The `--summary` flag checks:
- **Version**: `pyproject.toml` has a version
- **Changelog**: `CHANGELOG.md` has an entry for the version
- **Unreleased section**: `CHANGELOG.md` has an `[Unreleased]` section
- **Tests**: all unit tests pass

No workflow runs these checks. The release workflows do not stop a tagged release when a check fails, so
run the checker by hand before you tag. `just release-check` runs another script,
`scripts/release_validator.sh`, which checks that the version and license agree in `package.xml`,
`pyproject.toml` and the macros.

---

## Support & Contributing

### Questions?

1. Look at the examples in the `examples/` directory.
2. Read `CHANGELOG.md` for recent changes.
3. Read `TODO.md`: it links to the GitHub Issues with the planned features.
4. Open an issue on GitHub.

### Found a Bug?

1. Write down the error message.
2. Read `fc_export.log` for details.
3. Open an issue with:
   - OS and FreeCAD version
   - Your config file
   - The error message
   - Steps to reproduce

### Want to Contribute?

See `AGENTS.md` for the development rules.

---

## Version History

See `CHANGELOG.md`.
