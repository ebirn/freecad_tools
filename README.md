# FreeCAD Tools for 3D Printing

A comprehensive collection of Python utilities for converting FreeCAD designs to 3MF format optimized for 3D printing with PrusaSlicer. Automate exports, embed metadata, position bodies, and preserve printer settings.

## What It Does

**freecad_tools** bridges FreeCAD with modern 3D printing workflows by providing:

- **🎯 3MF Export**: Convert FreeCAD bodies to 3MF files with embedded mesh data, ready for PrusaSlicer
- **🔄 Body Rotation & Positioning**: Specify exact orientation and position in config (no manual adjustment in slicer needed)
- **📊 Metadata Embedding**: Embed project info, version, author, and git metadata directly in 3MF files
- **📄 TechDraw Export**: Extract technical drawings to PDF for documentation
- **📋 Bill of Materials**: Auto-generate BOM CSV from assemblies with custom fields
- **🏷️ Body Marking**: Mark bodies in FreeCAD for automatic export detection
- **⚙️ Parametric Variants**: Generate multiple design variations using FreeCAD macros
- **✍️ Text Engraving**: Personalize parts with custom text stamps and font files
- **📋 Template Support**: Preserve PrusaSlicer printer settings across exports
- **🔗 Git Integration**: Automatically capture commit hash, branch, and tags in exports
- **🚀 Automation**: Use with pre-commit hooks for automatic exports on push

---

## Quick Start (5 Minutes)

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

That's it! Your 3MF file is ready for printing.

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

The release `v0.6.0` has no `--doctor` option. The clone is on `main`, which has it.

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

The hooks run with the `python3` on your `PATH`. That `python3` needs PyYAML and `lib3mf`. The virtual environment of the clone has them: activate it with
`source /path/to/freecad_tools/.venv/bin/activate`.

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

Your repository refers to `freecad_tools` in three places:

| Place | Value now | After a release newer than `v0.6.0` |
| --- | --- | --- |
| `uses:` in the workflows | `@main` | `@vX.Y.Z` |
| `container_image:` in the workflows | not set (`freecad-latest`) | `ghcr.io/ebirn/freecad_tools:freecad-vX.Y.Z` |
| `rev:` in `.pre-commit-config.yaml` | `v0.6.0` | `vX.Y.Z` |

Change the workflow reference and `container_image` together. There is no container image for `v0.6.0`,
so the workflows use `@main` until a newer release exists. Reference: [Pinning](#pinning).

### Upgrade freecad_tools

Do these steps when you change the pinned version:

1. Read [`CHANGELOG.md`](CHANGELOG.md) from your version to the new one. Look for changed config keys,
   changed workflow inputs and the sections `Breaking Changes` and `Changed`.
2. In the clone, check out the new version: `git fetch --tags && git checkout vX.Y.Z && uv sync`.
3. In your project, run `freecad-export --doctor --config .freecad_tools/config.yml` and
   `freecad-export --dry-run`. The dry run also validates the config against the schema.
4. Fix each error and each deprecation warning. Reference: [Backward Compatibility](#backward-compatibility).
5. On a branch, change the three places in the table above and open a pull request. Expected result:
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
| `--doctor` | | Check the environment and exit (no export); see [Diagnosing setup issues](#diagnosing-setup-issues) |
| `--json` | | With `--doctor`: print the report as JSON |
| `--printables` | | Build the Printables upload package from existing outputs, skip export |
| `--help` | `-h` | Show usage information |

**GUI Session Modes**:
- `item` (default): run GUI tasks as each export item is processed.
- `run`: queue GUI tasks and execute them in one shared FreeCAD GUI session after non-GUI export steps.

For practical end-to-end runs in this repository:

```bash
make export
```

To remove generated artifacts from `test_output/`:

```bash
make clean
```

Equivalent `just` recipes:

```bash
just export
just export-list
just export-item <name>
just gcode-bounds test_output/gcode/<file>.gcode
```

### Container Image Workflow

This repository builds two container images and publishes them to GHCR with
`.github/workflows/build-container-image.yml`. The build runs after CI passes for a push to a branch
or a `v*` tag, and by hand (`workflow_dispatch`).

| Variant | FreeCAD | Tags |
| --- | --- | --- |
| `freecad` | yes | `freecad-latest` (default branch), `freecad-<branch or tag>`, `freecad-<7-char commit SHA>` |
| `tools` | no | `latest` (default branch), `tools-<branch or tag>`, `tools-<7-char commit SHA>` |

Examples: `freecad-main`, `freecad-v0.5.0`, `tools-main`. The images are built for `linux/amd64` only.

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

`freecad_tools` publishes two reusable workflows that a FreeCAD project repository calls with `uses:`:

- `.github/workflows/reusable-build-3mf-artifacts.yml`: runs the export in the `freecad` container
  image and uploads the generated files as the artifact `freecad-tools-artifacts`.
- `.github/workflows/reusable-publish-release.yml`: checks `bundle_paths`, runs the export with the
  build workflow, and publishes a GitHub release. `is_rolling_release: true` gives the rolling
  release `nightly`; `false` gives a versioned release.

They use only files of the calling repository. You need no other repository and no local copy of
`freecad_tools`.

#### Caller workflows to copy

Copy these files to `.github/workflows/` in your repository. Change only the project name and the paths.

| File | Trigger | Calls | Permissions |
| --- | --- | --- | --- |
| [`examples/workflows/ci.yml`](examples/workflows/ci.yml) | push to `main`, pull request, by hand | `reusable-build-3mf-artifacts.yml` with `dry_run: true` | `contents: read` |
| [`examples/workflows/nightly.yml`](examples/workflows/nightly.yml) | every night, by hand | `reusable-publish-release.yml` with `is_rolling_release: true` | `contents: write`, `actions: read` |
| [`examples/workflows/tag.yml`](examples/workflows/tag.yml) | push of a `v*` tag, by hand with `release_tag` | `reusable-publish-release.yml` with `is_rolling_release: false` | `contents: write`, `actions: read` |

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
| `container_image` | `ghcr.io/ebirn/freecad_tools:freecad-latest` | Image that runs the export. See [Pinning](#pinning). |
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
| `container_image` | `ghcr.io/ebirn/freecad_tools:freecad-latest` | Image that runs the export. See [Pinning](#pinning). |
| `output_root` | `generated` | Output root of the export. All of it goes into the artifact. |
| `techdraw_timeout` | `300` | TechDraw timeout in seconds. |
| `is_rolling_release` | `false` | `true`: release `nightly`, updated in place on each run. `false`: versioned release. |
| `release_tag` | `""` | Tag of a versioned release. Empty: the pushed tag; a run that is not a tag push then fails. Ignored when `is_rolling_release` is `true`. |
| `bundle_name` | `demo-artifacts` | File name of the assets: `<bundle_name>.tar.gz` and `.zip`. A versioned release adds `-<tag>`. |
| `bundle_paths` | `README.md .freecad_tools/config.yml example.FCStd .github/workflows` | Space-separated repository files or directories in the bundle. Each must exist, or the run fails. The checksums in the release notes cover every file in them. The default suits only the demo project: set your own. |
| `generated_paths` | `generated` | Space-separated paths of generated files in the bundle, relative to `output_root`. Missing paths are skipped. A path that also exists in the repository is taken from the repository. The default `generated` takes the full export output. |
| `asset_paths` | `""` | Glob patterns of files to attach to the release as separate assets, next to the two archives. See the notes below. |

#### Pinning

The examples use `@main`. Do not pin to `v0.6.0`: it fails when `bundle_paths` contains a directory
(fixed on `main`, #57), and the registry has no image for it. Pin when a release after `v0.6.0` exists.

The workflow reference does not pin the tool. `container_image` defaults to `freecad-latest`, which
changes with every push to the default branch. To pin, set both to the same version:

```yaml
jobs:
  publish:
    uses: ebirn/freecad_tools/.github/workflows/reusable-publish-release.yml@vX.Y.Z
    with:
      container_image: ghcr.io/ebirn/freecad_tools:freecad-vX.Y.Z
      # other inputs as in examples/workflows/nightly.yml
```

`examples/workflows/ci.yml` needs the same two changes: `@vX.Y.Z` and `container_image`.

To pin to a commit, use `@<full commit SHA>` and `freecad-<first 7 characters of the SHA>`.
An image exists only if CI passed and the image build ran for that tag or commit. Look it up in the
[package list](https://github.com/ebirn/freecad_tools/pkgs/container/freecad_tools) before you pin.
On 2026-12-28 there were images for `v0.5.0` and none for `v0.6.0`.

- `bundle_paths` are required repository files or directories; workflow fails if any path is missing.
- `generated_paths` are optional generated directories/files included when present.
- Checksums are generated from `bundle_paths` (every file inside a listed directory, sorted) and published in release notes.
- `dry_run: true` validates `bundle_paths` and the export config only. It creates or changes no tag, release or asset.
- `asset_paths` (optional) attaches files directly to the release, next to the two archives. It takes glob
  patterns separated by spaces or newlines, relative to the repository root, for example
  `asset_paths: prints/*.3mf docs/*.csv docs/*.pdf`. Patterns can match generated files (from `generated_paths`)
  and committed files. A pattern without a matching file fails the job before the release changes.
- Release assets have no folders, and GitHub replaces special characters in asset names (a space becomes `.`).
  If two selected files, or a file and an archive, get the same asset name, the job fails before the release
  changes and names both paths.
- Selected files must be regular files inside the repository: a symlink, an absolute pattern or a pattern with a
  `..` component fails the job. A file name that keeps no allowed character (for example only non-ASCII letters)
  fails the job. Asset names are compared without case. `**` is not supported (it acts like `*`).
- On the rolling `nightly` release with `asset_paths` set, the job deletes every asset that the run did not
  upload, after all uploads succeeded. This also deletes assets added by hand. Versioned releases and all other
  releases keep their assets.
- If the upload fails, the tag and the release notes are already updated, and `--clobber` has already deleted
  the old asset of each name it replaced. So an asset can be missing until the next successful run, which repairs
  the release. Only the stale-asset cleanup is skipped completely.
- A versioned release that you publish again with fewer files keeps its older assets, so its notes then list
  fewer assets than the release holds.
- For stable pipelines, pin reusable workflow usage to a tag or commit SHA instead of `@main`.

### Publishing Runbooks (Operator Guide)

This section is a practical checklist for operators maintaining consumer repos that use
the reusable workflows.

#### Who Does What

- **Contributor**: updates CAD/docs/config and opens PRs.
- **Operator**: runs publishing workflows, reviews run output, and manages releases/tags.

#### Nightly Release Runbook

Use this when you want a rolling, latest bundle for testing/download.

1. Ensure workflow reference is current in your consumer repo:
   - `ebirn/freecad_tools/.github/workflows/reusable-publish-release.yml@<ref>` with `is_rolling_release: true`
2. Confirm required bundle inputs exist in your repo:
   - every path listed in `bundle_paths`
3. Trigger workflow manually (`workflow_dispatch`) once after config changes.
4. Verify jobs complete:
   - `validate-release-readiness`
   - `validate-export-config / build-3mf-artifacts`
   - `publish-release`
5. Open the `nightly` release and confirm assets:
   - `<bundle>.tar.gz`, `<bundle>.zip`
   - notes include checksum block
   - the `nightly` tag points to the commit that the run built (each run moves it)
   - the release is a prerelease, so GitHub never shows it as "Latest": `/releases/latest` links do not
     find it
6. If GitHub rejects moving the tag, the log shows its message. Possible causes: a tag ruleset or protected
   tag, an immutable release, a token without `contents: write`, or commits that change `.github/workflows`.
   Delete the release and tag once (`gh release delete nightly --cleanup-tag --yes`), then run the workflow again.

#### Tagged Release Runbook

Use this for versioned, reproducible releases.

1. Ensure workflow reference is current:
   - `ebirn/freecad_tools/.github/workflows/reusable-publish-release.yml@<ref>` with `is_rolling_release: false`
2. Verify `bundle_paths` and expected generated directories.
3. Trigger by tag push (`v*`) or manual dispatch with `release_tag`.
4. Verify jobs complete:
   - `validate-release-readiness`
   - `validate-export-config / build-3mf-artifacts`
   - `publish-release`
5. Confirm GitHub release exists for the intended tag with:
   - release notes
   - `.tar.gz` and `.zip` assets
   - checksum section in notes

#### Troubleshooting Quick Guide

- **Missing required bundle path**
  - Symptom: readiness job fails before export.
  - Fix: correct `bundle_paths` or commit the missing files.

- **Artifact download failure in publish job**
  - Symptom: `gh run download` fails for `freecad-tools-artifacts`.
  - Fix: inspect `validate-export-config` job and resolve export/container errors first.

- **Container/export failures**
  - Symptom: failure in `build-3mf-artifacts` during container run.
  - Fix: verify `config_path`, `project_root`, and FreeCAD export config validity; rerun in dry-run first.

- **Unexpected release contents**
  - Symptom: missing docs/prints in final archive.
  - Fix: ensure `generated_paths` matches actual generated output directories.

- **Reference drift**
  - Symptom: behavior changed unexpectedly after upstream workflow updates.
  - Fix: pin the workflow reference and `container_image` together (see [Pinning](#pinning)).

#### Fresh-User Trial Checklist

Use this to validate docs/workflows from a clean operator perspective:

1. Start from a fresh clone of consumer repo.
2. Follow only README runbook instructions.
3. Run nightly workflow manually.
4. Run tagged workflow manually with a test tag name.
5. Confirm release assets and notes without using local tribal knowledge.
6. Record any ambiguous step and update README immediately.

#### Fresh-User Trial Report (Latest)

Most recent trial date: `2026-05-09`

Trial target repository:
- `ebirn/freecad_release_demo`

Executed workflow runs:
- Nightly (candidate branch): `https://github.com/ebirn/freecad_release_demo/actions/runs/25598613599`
- Tagged (candidate branch): `https://github.com/ebirn/freecad_release_demo/actions/runs/25598663410`
- Nightly (post-merge `@main` baseline): `https://github.com/ebirn/freecad_release_demo/actions/runs/25599105399`
- Tagged (post-merge `@main` baseline): `https://github.com/ebirn/freecad_release_demo/actions/runs/25599105988`

Observed result:
- All workflow jobs completed successfully.
- Release assets and notes were generated as expected.
- No internal `freecad_tools` script dependency was required in caller repositories.

#### Wiki Runbook Outline (Copy to Wiki)

Suggested wiki pages for operator-facing publishing docs:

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

**Config File Discovery** (when not specified):
1. `.freecad_tools/config.yml` (per-project unified config)
2. `.freecad_tools/export.yml` (legacy per-project export config)
3. `export_config.yml` (legacy config in current directory)

### Output Root Override

You can relocate generated outputs (3MF, TechDraw PDFs, screenshots, BOM CSV, slicer G-code)
without changing individual paths in each export item.

Supported controls:
- CLI: `--output-root PATH`
- Environment: `FREECAD_TOOLS_OUTPUT_ROOT`
- Config: top-level `output_root: PATH`

Precedence:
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

With this config, files resolve under `generated/`:
- `generated/prints/demo.3mf`
- `generated/docs/Demo.pdf`
- `generated/docs/images/...`
- `generated/docs/bom.csv`

The output root applies to every relative output path: explicit paths, each entry of a `bom` list, and the
defaults for paths you leave out. Slicer G-code without `slicer.output_dir` goes next to the 3MF file. The
defaults, relative to the output root:

| Output | Default |
| --- | --- |
| 3MF (`output`) | `prints/<name>.3mf` |
| TechDraw PDF (`techdraw.output_dir`) | `docs/<name>.pdf` |
| BOM CSV (`bom.output`) | `docs/<name>_bom.csv` |
| Screenshots (`screenshots.output_dir`) | `prints/images/` |

### Batch Runs

Run several export configs (also from different projects) as one queue. Each job runs
`export.py` in its own subprocess, exactly like a separate manual run:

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

- Each job runs with its project root as working directory: the parent of `.freecad_tools/`, else the
  config's folder. Relative paths in the config (`source:`, `output:` and so on) resolve there, not against
  the batch file's folder. `~` is expanded in `config` and `output_root`.
- `--dry-run`, `--slicer-dry-run` and `-v` apply to every job. `--name`, `--list-exports`, `--output-root`,
  `--gui-only`, `--screenshots-only` and a config argument are errors with `--batch` (set `config` and
  `output_root` per job). `--jobs` and `--continue-on-error` are errors without `--batch`.
- Each job logs its status (`pending`, `running`, `success`, `failed`, or `skipped` after an earlier
  failure) and its duration. A summary of all jobs follows at the end.
- The exit code is `1` if any job failed, else `0`. After Ctrl-C no new job starts, running jobs end,
  the summary is printed and the exit code is `130`.
- With `--jobs` greater than 1, the output of the jobs is interleaved. Jobs with the same project root
  share its `fc_export.log`, and they must not write the same output files when they run in parallel.
- There is no per-job timeout.

### Printables Upload Package

Printables.com has no public upload API. `--printables` prepares everything for a manual upload
from outputs that already exist (run the export first). It does not run FreeCAD.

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
  (headings, lists, bold, italic, inline code)
- `printables/<title>/printables_metadata.json` - your keys plus the staged `files` and `images` lists
- `printables/<title>.zip` - the same content as one archive

- `printables/<title>/description.html` and `description.txt` cover headings (`#` to `###`), `-`/`*` and
  numbered lists, `**bold**`, `*italic*`, `` `code` `` and fenced code blocks. Not converted (kept as plain text):
  nested lists, tables, links, images, `####` and deeper headings.

The command fails, and changes nothing on disk, if:
- a pattern matches no files, two files have the same name, or a pattern is absolute or contains `..`
- `output_dir` is absolute, contains `..` or is the output root itself
- `<output_dir>/<title>/` or `<output_dir>/<title>.zip` exists but was not made by this command
  (it only replaces a folder that contains `printables_metadata.json`)
- the section contains `images`, `description_html` or `description_text` (these keys are generated)

Files under `output_dir` are never collected, so a package does not contain an earlier package.
`--printables` cannot be combined with `--dry-run`, `--name`, `--list-exports`, `--gui-only` or
`--screenshots-only`. The pre-commit hook does not run it.

Manual upload on printables.com:
1. Click **Upload model**. Drag in the files from `files/` (3MF/STL as model files, PDF and CSV as other files).
2. Drag in the images from `images/`.
3. Open `description.html` in a browser, copy the rendered text and paste it into the description field
   (or paste `description.txt`).
4. Copy the title, summary, tags and license from `printables_metadata.json`, pick a category, and publish.

---

## Body Selection Modes

**NEW!** Explicitly control how bodies are selected for export with the `body_source` field.

| Mode | Description | Use Case |
|------|-------------|----------|
| `config` | Bodies explicitly listed in config | Full control, reproducible exports |
| `properties` | Bodies marked with `ExportTo3MF` property in FreeCAD | Flexible, visual selection |

### Config Mode: `body_source: config`

Bodies are specified explicitly in the YAML config. This is the default mode when `bodies` list is provided.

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

Bodies are selected automatically based on FreeCAD custom properties. No `bodies` list needed.

```yaml
export:
  - name: PropertyExport
    source: MyDesign.FCStd
    body_source: properties   # No bodies list - use properties
    output: prints/output.3mf
```

**Required Properties** (added automatically by `macros/set_export_properties.py`):

| Property | Type | Default | Description |
|----------|------|---------|-------------|
| `ExportTo3MF` | App::PropertyBool | false | Set to `True` to export this body |
| `ExportCount` | App::PropertyInteger | 1 | Number of copies to export |
| `ExportRotation` | App::PropertyRotation | identity | Orientation (axis+angle format) |

**All properties are grouped under `freecad_tools` in the FreeCAD Properties panel.**

**Axis+Angle Rotation Format** (matches FreeCAD GUI display):
```yaml
rotation:
  axis: [0, 0, 1]   # X, Y, Z direction vector (normalized automatically)
  angle: 45         # Degrees (positive = counter-clockwise)
```

**Example**: Rotate 90° around X-axis:
```yaml
rotation:
  axis: [1, 0, 0]
  angle: 90
```

**Why Axis+Angle?**
- Unambiguous (no Euler angle convention confusion)
- No gimbal lock issues
- Matches what FreeCAD displays in Properties panel
- `FreeCAD.Rotation` objects use this format natively

### Backward Compatibility

If `body_source` is not specified, it is inferred from the `bodies` list:
- **With `bodies` list**: defaults to `config` mode (with deprecation warning)
- **Without `bodies` list**: defaults to `properties` mode (with deprecation warning)

**Migration**: Add `body_source: config` or `body_source: properties` to your configs to suppress warnings.

#### Config Format Compatibility

`tests/test_config_backward_compat.py` checks each format below against its fixture in
`tests/fixtures/legacy_configs/`.

| Format | Status | Since / changed in |
|--------|--------|--------------------|
| `export_config.yml` in the project root | Supported (last discovery fallback) | v0.1.0 |
| `.freecad_tools/export.yml` | Supported (second discovery candidate) | v0.1.0; `.freecad_tools/config.yml` preferred since v0.6.0 |
| `bodies` list without `body_source` | Deprecated: inferred as `config`, warning | v0.3.0 |
| No or empty `bodies` without `body_source` | Deprecated: inferred as `properties`, warning | v0.3.0 |
| Euler rotation `rotation: [x, y, z]` | Supported | v0.1.0 |
| Axis/angle rotation `rotation: {axis: [x, y, z], angle: deg}` | Supported | v0.3.0 |
| `bom:` as a single mapping | Supported | v0.2.0 |
| `bom:` as a list of mappings | Supported | v0.3.0 |
| `generate_variant_configs` `param1_name`/`param1_values` | Removed: generates nothing, prints a message that names the `parameters` list; `--dry-run` reports a schema error | v0.6.0 |

---

### Setting Properties via Macro

Use the `macros/set_export_properties.py` macro to set export properties on bodies:

**GUI Mode** (run from FreeCAD Macro menu):
1. Select bodies in the 3D view
2. Run the macro
3. All selected bodies get export properties with `ExportTo3MF=True`

**CLI Mode**:
```bash
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd \
  /path/to/freecad_tools/macros/set_export_properties.py \
  MyDesign.FCStd Body1 --count 3 --rotation-axis 0 0 1 --rotation-angle 45
```

**List all objects and their properties**:
```bash
freecadcmd /path/to/freecad_tools/macros/set_export_properties.py MyDesign.FCStd --list
```

---

## Common Use Cases

### 1. Simple Export (Basic)

Export bodies from FreeCAD to 3MF:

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
- Reads `MyDesign.FCStd`
- Exports "Body" and "Body002" as mesh objects
- Creates `prints/SimpleProject.3mf`
- Ready to open in PrusaSlicer

---

### 2. Export with Orientation (NEW!)

Position bodies exactly where they should be without manual adjustment.

**Two rotation formats supported:**

**Euler Format** (existing, backward compatible):
```yaml
rotation: [0, 0, 45]  # [X, Y, Z] degrees around the fixed document axes: X first, then Y, then Z
```

**Axis+Angle Format** (NEW - matches FreeCAD GUI):
```yaml
rotation:
  axis: [0, 0, 1]   # Direction vector (normalized automatically)
  angle: 45        # Degrees around that axis
```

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

**Why this matters**:
- ✅ Pre-positioned for optimal printing
- ✅ Save time in PrusaSlicer
- ✅ Consistent orientation across exports
- ✅ Supports multiple copies with different positions
- ✅ Axis+Angle format matches FreeCAD Properties panel display

**How rotation and position work**:

The body is exported with the coordinates of its own shape: its `Shape` with the body's own Placement. The
Placement of an `App::Part` container that holds the body is not applied. Then the transform is applied:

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
- On a problem the export fails and writes no 3MF file. The error names the parts and gives the distance over
  the edge or the shared volume. All problems of an item (plate problems and missing bodies) are reported
  together. A real export stops at the first item that fails; `--dry-run` makes the same checks and reports
  the problems of all items.
- The check also covers `body_source: properties` and repeated bodies (`ExportCount`).
- Not checked: part height, parts above the bed, distance between parts, brim and skirt. Without `plate`,
  nothing is checked.

---

### 3. Export with Metadata

Embed project information directly in the 3MF file:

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

**Auto-Added Metadata** (if in git repo):
- `GitCommit`: Commit hash (short form)
- `GitBranch`: Current branch name
- `GitTags`: Any tags on current commit
- `GitRemote`: Repository URL

**View in PrusaSlicer**:
- Open the 3MF file
- Metadata appears in object properties
- Track which version of the model is on your print bed

---

### 4. Multiple Exports at Once

Export multiple designs from one config:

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

**Result**: Three 3MF files created, all with metadata and git info

---

### 5. Export Only Marked Bodies

Mark bodies in FreeCAD and let the tool find them automatically:

**In FreeCAD**:
1. Select a body in the tree
2. Add custom property:
   - Name: `ExportTo3MF`
   - Type: Boolean
   - Value: `True`
3. Repeat for all bodies to export

**In config** (leave bodies empty):
```yaml
export:
  - name: AutoExport
    source: MyDesign.FCStd
    bodies: []  # Empty = use marked bodies
    output: prints/AutoExport.3mf
```

**Benefits**:
- ✅ No need to update config when adding bodies
- ✅ Visual marking in FreeCAD (custom property is visible)
- ✅ Flexible - mark different sets for different exports

---

### 6. Keep STL Files for Inspection

Sometimes you want to inspect the intermediate STL files:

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

**Use cases**:
- Inspect mesh quality before printing
- Use in other tools (Meshmixer, etc.)
- Debug export issues

---

### 7. Export TechDraw Pages to PDF

Extract technical drawings from your FreeCAD documents:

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
TechDraw PDF export uses a two-step pipeline:
1. FreeCAD GUI binary exports individual page PDFs via `TechDrawGui.exportPageAsPdf()`
2. Pages are merged with optional cover page (metadata, TOC, BOM) and instructions

This requires the FreeCAD GUI binary (not freecadcmd). On macOS it runs headlessly without displaying a window. Set `FREECAD_GUI_BINARY` environment variable if FreeCAD is not in a standard location.

**Why use this**:
- Keep technical drawings in sync with CAD model
- Embed in documentation
- Version control drawings alongside 3MF
- PDF preserves all annotations, hatching, dimensions, and balloons

---

### 8. Generate Publication Screenshots

Generate publication-ready screenshots (Thingiverse/Printables) using the FreeCAD GUI renderer.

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
- Requires the FreeCAD GUI binary (not `freecadcmd`).
- Screenshot failures are non-fatal to the main export.

---

### 9. Generate Bill of Materials (BOM)

Automatically extract parts lists from assemblies:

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

The CSV is written for every item with `bom:`. It needs no `techdraw:` entry and does not start the FreeCAD
GUI. With `techdraw:`, the PDF also contains the BOM (the last one of a `bom` list). `--screenshots-only`
writes no BOM. Without `output`, the CSV goes to `docs/<name>_bom.csv`. `output_root` applies to every BOM
path (see "Output Root Override").

**BOM Sources** (tried in order):

1. **`assembly`** - FreeCAD 1.0+ native Assembly workbench
   - Reads assembly tree and counts duplicates
   - Most detailed and accurate

2. **`spreadsheet`** - FreeCAD Spreadsheet workbench
   - Reads cells from "BOM" spreadsheet
   - Good for manual part lists

3. **`parts`** - Fallback to Part/Body objects
   - Lists all Part and Body objects in document
   - Simple but less detailed

**Custom Spreadsheet Name**:
```yaml
bom:
  source: spreadsheet
  spreadsheet_name: "ComponentList"  # If not named "BOM"
  output: docs/parts.csv
```

**Spreadsheet layout**: a sheet is the place to list bought parts such as tubing, wire or screws next to the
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

**What gets generated**:
- CSV file with columns matching the BOM source:
  - **Assembly**: Columns from BomObject (e.g., `Index`, `Name`, `Description`, `File Name`, `Quantity`)
  - **Spreadsheet**: `label`, `quantity`, plus the custom fields from columns C onward (see "Spreadsheet layout")
  - **Parts**: `label`, `quantity`, plus any custom fields
- Example output (assembly source):
  ```
  Index,Name,Description,File Name,Quantity
  1,Bearing 608,8mm Ball Bearing,Bearing.FCStd,4
  2,Housing,Main housing,Housing.FCStd,1
  ```

**Why use this**:
- ✅ Track bill of materials alongside design
- ✅ Pricing and vendor info
- ✅ Auto-count duplicates in assemblies
- ✅ Easy import to spreadsheets for procurement

---

## Full Configuration Reference

### Top-Level Configuration

```yaml
output_root: generated               # Optional: base dir for relative output paths
export:
  - name: Example
    source: example.FCStd
```

Notes:
- `output_root` applies to relative output fields (`output`, `techdraw.output_dir`, `screenshots.output_dir`, `bom.output`, `slicer.output_dir`), to every entry of a `bom` list, and to the defaults of these fields.
- Absolute paths are preserved.
- `source` remains resolved from project/config location.

### TechDraw and Screenshot Source Selectors

An export item with a `techdraw:` mapping must set `techdraw_source`. An export item with a
`screenshots:` mapping must set `screenshot_source`. Without them the config validation fails.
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
  enabled: true                     # Boolean, or use short form: screenshots: true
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
- Native-profile mode only: no profile translation between slicers.
- If `template` is set on the export item, profile fields may be omitted.
- Without `template`, provide either profile fields or `use_config_bundle: true`.
- For `engine: prusa`, if profile overrides are omitted and `template` is set, slicer settings are loaded from `Metadata/Slic3r_PE.config` in the template 3MF via a temporary `--load` config bundle.
- For `engine: orca`, if `template` is set and no explicit config bundle is provided, the same template config is passed via `--load-settings`.
- Prusa binary G-code may not be plain text; use `tools/gcode_bounds.py` to report XY bounds.

**Multiple BOMs from Different Assemblies**:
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
```
MyProject/
├── .freecad_tools/
│   └── config.yml          # ← Your config goes here
└── MyProject.FCStd
```

Use `examples/config.yml` as the starter template.

Or legacy location:
```
MyProject/
├── export_config.yml       # ← Alternative location
└── MyProject.FCStd
```

### Configuration Schema

The JSON Schema `tools/config.schema.json` (draft 2020-12) describes this file. `--dry-run` validates the
config against it in addition to the existing checks, and reports each problem with its location, for example
`Config schema error: export[0].bodies[2].rotation: 'angle' is a required property`. Unknown top-level keys are
errors, except extension keys that start with `x-` (for example `x-defaults: &defaults` for YAML anchors). Unknown
keys inside export items and macro sections are allowed.

For editor completion and validation (VS Code with the YAML extension, or any yaml-language-server client), add
this first line to `.freecad_tools/config.yml`:

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/ebirn/freecad_tools/main/tools/config.schema.json
```

A top-level `$schema: <url>` key also works. To pin a version, replace `main` with a release tag that includes the
schema.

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

Setup automatic exports when you push to git.

Requirements for the hook (`language: script`: it runs `hooks/freecad-export` with the `python3` on your `PATH`,
not in a pre-commit environment):

- FreeCAD installed locally (`freecadcmd` in a standard location or on `PATH`).
- PyYAML and `lib3mf` for that `python3` (`pip install PyYAML lib3mf==2.5.0`).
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

Manual export hooks use the same config discovery order as the CLI, so projects using the unified
`.freecad_tools/config.yml` do not need a legacy `.freecad_tools/export.yml` symlink:

```bash
pre-commit run freecad-export-manual --hook-stage manual
```

For consumer repos with `just`, Make, or shell wrappers, call the installed CLI directly when you need to pass
an export item name:

```just
export name:
    freecad-export --config .freecad_tools/config.yml --name {{name}}
```

`pre-commit run` accepts no extra arguments for a hook. To pass fixed arguments, set `args:` for the
hook in `.pre-commit-config.yaml`; the hook forwards them to the exporter:

```yaml
      - id: freecad-export-manual
        args: [--config, .freecad_tools/config.yml, --name, Moxon_OE1EBG_round]
```

### 2. Multiple Copies with Different Orientations

Export the same body multiple times with different positions:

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

Use FreeCAD macros to create multiple versions:

1. In FreeCAD, run macro:
   - `Macros > Execute > generate_variant_configs.py`

2. Dialog appears asking for:
   - Parameter spreadsheet name
   - Parameter names and values
   - Number of variations

3. Macro generates/updates `.freecad_tools/config.yml` under `macros.generate_variant_configs`

4. Config is reused for consistent variations

**Using Configuration Files** (skip the dialog):

Create `.freecad_tools/config.yml` manually:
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

When the macro runs, it will load its section from this config automatically (or show the dialog if not found).
The old `param1_name` / `param1_values` dialog-style keys are not supported; keep all variant parameters in the
`parameters` list.

The macro enables link copy-on-change by default so each array element can keep an independent selected configuration.
Newly-created managed `CopyOnChangeGroup` objects are tagged with the array name; `cleanup_untagged_copy_groups` keeps
one-time cleanup behavior for old untagged hidden groups from previous macro runs.

#### Zero-Setup Macro Workflow

All FreeCAD macros in this project work **standalone** from the FreeCAD GUI without requiring:
- Virtual environment activation
- External pip packages
- Setup beyond copying files

**How it works**:
1. Copy macro file (e.g., `generate_variant_configs.py`) to your FreeCAD project
2. Open FreeCAD and load your document
3. Go to **Macros > Execute macro...** (or Macro menu > your macro)
4. Select the macro and click Execute
5. Dialog appears (or config is auto-loaded from `.freecad_tools/config.yml`)
6. Your design is updated with variants/configurations

**Why it works**:
- Macros use only FreeCAD's built-in Python packages (PyYAML, PySide, stdlib)
- No venv required - FreeCAD's Python includes everything needed
- Config system auto-detects your project structure
- Tested to work with FreeCAD 1.1.1 bundled Python

**For power users** (batch automation):
If you're processing multiple documents via scripts, you can invoke macros programmatically:
```bash
freecadcmd -c "exec(open('generate_variant_configs.py').read())"
```

### 4. Engrave Custom Text on Parts (Text Stamp Macro)

Add personalized text engraving to your 3D parts with customizable font files, sizes, and pocket depth.

**Features**:
- **Config-Driven**: All parameters stored in `.freecad_tools/config.yml`
- **Interactive Dialog**: Choose font, size, depth, and text in a user-friendly dialog
- **Face Selection**: Select which surface to engrave on
- **Automatic Pocketing**: Creates pocket feature to engrave text

**Quick Start** (from FreeCAD GUI):

1. Open your FreeCAD document
2. Select a body and the face where you want to engrave
3. Go to **Macros > Execute > text_stamp.py**
4. Dialog appears with options:
   - **Text to Engrave**: Enter the text to engrave
   - **Font File**: Choose a `.ttf` or `.otf` font file
   - **Size**: Font size in mm (default: 10mm)
   - **Depth**: Pocket depth in mm (default: 1mm)
5. Click **OK** - text is engraved!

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

**Variable Substitution**: text entered in the dialog supports `{variable}` placeholders, applied before
engraving. Built-in variables are always available: `{date}` (current date, `YYYY-MM-DD`), `{timestamp}`
(current ISO timestamp), `{git_branch}`, and `{git_commit}` (short hash), plus any custom keys defined
under `macros.text_stamp.substitutions` in the config above. The dialog's "Text to Engrave" field shows a
help hint listing the available variables, and a live preview updates as you type. For example, with the
config shown above, entering `{project_name} v{version}` engraves `MyAntenna v2.1`, and `Made {date}`
engraves something like `Made 2026-07-06`. Unknown/undefined `{variable}` tokens are left in the text as
literal placeholders (e.g. `{typo}` stays `{typo}`) rather than raising an error.

### 5. Template Metadata Merging

When you specify both a template and metadata in your config, they are merged:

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

**How merging works**:
1. Template 3MF metadata is read (e.g., `PrinterName`, `MaterialProfile`)
2. Your export metadata is merged on top
3. Export values take precedence over template values for the same key
4. Result contains both template and export metadata

**Creating a Template**:
1. Configure your printer settings in PrusaSlicer
2. Export/save as `template_print_settings.3mf`
3. Reference in config with `template:` key
4. Keep one template per printer setup (e.g., `template_prusa_mk3s.3mf`)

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
│   └── workflows/                      # Caller workflows: ci.yml, nightly.yml, tag.yml
│
├── .pre-commit-hooks.yaml              # Hook definitions for projects
├── pyproject.toml                      # Python dependencies
└── uv.lock                             # Locked dependency versions
```

---

## Installation

### Option 1: Install from PyPI (Recommended for CLI users)

```bash
pip install freecad-tools
```

This installs the `freecad-export` command globally:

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

2. **Create virtual environment and install dependencies**:
   ```bash
   uv sync
   ```

   Or without uv:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e .
   ```

3. **Verify installation**:
   ```bash
   freecad-export --help
   # Or run directly:
   python3 tools/export.py --help
   ```

### System Requirements

- **Python**: 3.10 or higher
- **FreeCAD**: v0.20+ (v1.0+ required for Assembly BOM features)
- **OS**: macOS, Linux, or Windows
- **Dependencies**: PyYAML, lib3mf, pypdf, reportlab (auto-installed via `uv sync`)

---

## Macro Helper API

For macro developers, `macro_helper.py` provides utilities:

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
set_body_property(obj, "ExportTo3MF", True, property_type="App::Bool")
```

---

## Troubleshooting

### Diagnosing setup issues

Run this first. It only reads the environment and changes nothing:

```bash
freecad-export --doctor                       # or: python3 tools/export.py --doctor
freecad-export --doctor --config my.yml       # also validate this config
freecad-export --doctor --json                # machine-readable, for CI and agents
```

It checks the Python version, `freecadcmd` (with its FreeCAD version), the FreeCAD GUI binary, `lib3mf`,
the slicers and the config file. Each check prints `ok`, `warn` or `missing`, what it found, and a hint.
The JSON output is a list of objects with `name`, `status`, `detail` and `hint`.

The exit code is 1 if any check is `missing`. Python and `freecadcmd` are always required. With a config,
`lib3mf` is required, the GUI binary is required if an item uses `techdraw` or `screenshots`, and each
enabled slicer is required unless it has `dry_run: true` or `run_after_export: false`. Without a config these are only warnings, and a missing config is a warning too.

### "FreeCAD not found"

The tool can't find your FreeCAD installation:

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

Search order: `FREECAD_CMD` env var, then the standard install locations (macOS app bundle, `/opt/freecad`,
`/usr/bin`, `/usr/local/bin`; on Windows `%PROGRAMFILES%\FreeCAD*\bin` and `%LOCALAPPDATA%\Programs\FreeCAD*\bin`),
then `freecadcmd` on `PATH`. For a non-standard install, point the env vars at the binaries:

```bash
export FREECAD_CMD=/path/to/freecadcmd          # 3MF export
export FREECAD_GUI_BINARY=/path/to/FreeCAD      # TechDraw PDF + screenshots
```

Slicers are found on `PATH` or in their default install locations; set `slicer.binary` in the config to override.

### "Body not found" error

A body in `bodies` does not exist in the source document, has no shape, or cannot be exported. The export
fails with a non-zero exit code and writes no 3MF file for that item (a 3MF of that item from an earlier run
is removed). An empty body (null shape) counts as "no shape". The error names the export item, the
source file and the body, and lists the available bodies as `Label (Name)`. `--dry-run` reports the same
error for every wrong name of all items in one run.

**Solution**: Use the Name or the Label from the error's list of available bodies (Name is matched first,
then Label). In FreeCAD, select the body in the tree and read "Label" and "Name" in the Property view.

### "3MF file not created"

Check the export log:

```bash
cat fc_export.log
```

**Common issues**:
- Invalid FreeCAD file path
- Body has no shape/geometry
- Permissions issue with output directory

### STL files too large

Adjust tessellation (mesh quality):

The tool auto-calculates based on object size (0.1% of max dimension). For finer control, create an issue on GitHub.

---

## Features Comparison

| Feature | Basic | Advanced |
|---------|-------|----------|
| Export to 3MF | ✅ | ✅ |
| Multiple bodies | ✅ | ✅ |
| **Body rotation** | ❌ | ✅ |
| **Body positioning** | ❌ | ✅ |
| **Metadata embedding** | ❌ | ✅ |
| **TechDraw export** | ❌ | ✅ |
| **Bill of Materials** | ❌ | ✅ |
| **Git integration** | ❌ | ✅ |
| **Body marking** | ❌ | ✅ |
| **Auto-export hooks** | ❌ | ✅ |
| **Template support** | ❌ | ✅ |
| Keep STL files | ❌ | ✅ |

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

Once configured, exports happen automatically:

```bash
$ git push
Auto-exporting antenna design...
✓ Created antenna.3mf (2.4 MB)
✓ Embedded metadata (GitCommit: abc1234, GitBranch: main)
✓ Ready for printing in PrusaSlicer
```

---

## Tips & Best Practices

1. **Use body Labels**, not Names
   - Names: "Body", "Body002" (auto-generated, change when bodies reorder)
   - Labels: "Feed", "Cover" (user-friendly, stable)

2. **Commit your exports**
   - Keep printed 3MF files in version control
   - Track which version was printed
   - Revert to previous version if needed

3. **Use metadata for traceability**
   ```yaml
   metadata:
     Version: "1.2"  # Update with each design change
     Date: "2024-04-25"
     Notes: "First test print successful"
   ```

4. **Test rotations in FreeCAD first**
   - Rotate the body manually in FreeCAD
   - Note the rotation angles
   - Use in config

5. **Keep a template 3MF**
   - Export once from PrusaSlicer with ideal settings
   - Save as `template_print_settings.3mf`
   - Reference in config to preserve settings

---

## Next Steps

### Try These Examples

1. **Basic Export**: Copy example config, run export
2. **Add Rotation**: Add rotation to one body
3. **Add Metadata**: Include project info
4. **Setup Git Hooks**: Automate on push
5. **Multiple Variants**: Export 3-4 design versions

### Learn More

- **[Consumer Integration Guide](#consumer-integration-guide)**: Set up a FreeCAD project repository step by step
- **`CHANGELOG.md`**: What's new in each version
- **`examples/`**: Sample files to copy from
- **Issues on GitHub**: Ask questions or report bugs

---

## Testing

The project has comprehensive unit and integration tests.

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

**All Tests**:
```bash
make test-unit   # Unit tests only
make test-integration  # Integration tests only
make test-all     # Both unit and integration tests
```

### Makefile Targets

| Target | Description | Requires FreeCAD |
|--------|-------------|------------------|
| `test` | All unit tests | No |
| `test-unit` | Unit tests only | No |
| `test-integration` | Integration tests only | Yes |
| `test-all` | Unit + integration | Yes |

**Note**: Integration tests run via FreeCAD's Python (`freecadcmd`) and test actual FreeCAD document interactions. They mock the lib3mf subprocess calls, so lib3mf only needs to be installed in your venv, not in FreeCAD's Python.

### Coverage Reports

Generate HTML coverage reports for visual inspection:

```bash
# Unit tests with HTML coverage report
python3 -m pytest tests/ --ignore=tests/test_fc_export_integration.py --cov=tools --cov-report=html -v

# Open the report in browser
open htmlcov/index.html
```

The `htmlcov/` directory contains interactive coverage reports and is git-ignored.

### Writing New Tests

- Add **unit tests** in `tests/` for pure Python logic (no FreeCAD)
- Add **integration tests** in `tests/test_fc_export_integration.py` for FreeCAD-dependent code
- Use `@skip_if_no_freecad` decorator for tests requiring FreeCAD
- See `tests/conftest.py` for shared fixtures

### Quality Metrics

After each export, quality metrics are automatically collected and logged:

| Metric | Description |
|--------|-------------|
| Vertex Count | Total unique vertices across all meshes |
| Triangle Count | Total triangles across all meshes |
| STL Input Size | Combined size of all input STL files |
| 3MF Output Size | Size of generated 3MF file |
| Per-Body Metrics | Vertex/triangle counts per body (in debug logs) |

The metrics are logged at INFO level after successful exports:
```
Quality Metrics: 15420 vertices, 30840 triangles, 123456 bytes STL input, 98765 bytes 3MF output
```

---

## Release Validation

Before tagging a release, run the release readiness checker to verify your project is in a consistent state:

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

The `--summary` flag validates:
- **Version** — `pyproject.toml` has a version set
- **Changelog** — `CHANGELOG.md` has an entry matching the version
- **Unreleased section** — `CHANGELOG.md` has an `[Unreleased]` section for future changes
- **Tests** — all unit tests pass

The release workflows use these same checks as gates — a tagged release will fail if any check doesn't pass.

---

## Support & Contributing

### Questions?

1. Review examples in `examples/` directory
2. Check `CHANGELOG.md` for recent changes
3. Check `TODO.md` for planned features
4. Open an issue on GitHub

### Found a Bug?

1. Note the error message
2. Check `fc_export.log` for details
3. Open an issue with:
   - OS and FreeCAD version
   - Your config file
   - The error message
   - Steps to reproduce

### Want to Contribute?

See `AGENTS.md` for development guidelines.

---

## Version History

See `CHANGELOG.md` for complete release history.

---

**Happy Printing! 🖨️**

Made with ❤️ for the FreeCAD and 3D printing community.
