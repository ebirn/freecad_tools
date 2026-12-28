"""
printables.py - Build an upload-ready package for Printables.com (export.py --printables).

Preparation only: Printables has no public upload API, so this collects existing export
outputs into a staging folder, renders the description, writes printables_metadata.json
and zips it all. Upload by hand (see README "Printables Upload Package").
"""

import html
import json
import logging
import os
import re
import shutil
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
# Keys that control packaging; every other key in the section goes into the metadata JSON as-is.
CONTROL_KEYS = {"files", "output_dir", "description"}
MARKER = "printables_metadata.json"


# Emphasis only at word boundaries, so "M3*8 and M4*10" stays as written.
BOLD = re.compile(r"(?<![\w*])\*\*(?=\S)(.+?)(?<=\S)\*\*(?![\w*])")
ITALIC = re.compile(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])")
# Keys this tool writes into the metadata JSON.
GENERATED_KEYS = {"images", "description_html", "description_text"}


def _inline(text, as_html):
    """Apply bold/italic/code; backtick spans are kept verbatim."""
    out = []
    for index, part in enumerate(re.split(r"`([^`]+)`", text)):
        if as_html:
            part = html.escape(part, quote=False)
        if index % 2:
            out.append(f"<code>{part}</code>" if as_html else part)
            continue
        part = BOLD.sub(r"<b>\1</b>" if as_html else r"\1", part)
        out.append(ITALIC.sub(r"<i>\1</i>" if as_html else r"\1", part))
    return "".join(out)


def _blocks(markdown):
    """Yield (kind, text) per line: kind is h1-h3, ul, ol, p, blank, fence or pre (a line inside ``` fences)."""
    in_fence = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            yield "fence", ""
            continue
        if in_fence:
            yield "pre", line
            continue
        heading = re.match(r"^(#{1,3}) (.*)", stripped)
        number = re.match(r"^\d+\.\s+(.*)", stripped)
        if not stripped:
            yield "blank", ""
        elif heading:
            yield f"h{len(heading.group(1))}", heading.group(2)
        elif stripped.startswith(("- ", "* ")):
            yield "ul", stripped[2:]
        elif number:
            yield "ol", number.group(1)
        else:
            yield "p", stripped


def _close(out, open_block):
    if open_block == "pre":
        out[-1] += "</code></pre>"
    else:
        out.append(f"</{open_block}>")


def markdown_to_html(markdown):
    """Convert basic Markdown (headings, lists, bold/italic/code, fences) to HTML for the Printables editor."""
    out, open_block = [], None
    for kind, text in _blocks(markdown):
        if open_block and kind != open_block:
            _close(out, open_block)
            open_block = None
        if kind == "pre":
            # Lines are joined with "\n" below, so each code line stays on its own line.
            out.append(html.escape(text, quote=False) if open_block else "<pre><code>" + html.escape(text, quote=False))
            open_block = "pre"
        elif kind in ("ul", "ol"):
            if not open_block:
                out.append(f"<{kind}>")
                open_block = kind
            out.append(f"<li>{_inline(text, True)}</li>")
        elif kind == "p":
            out.append(f"<p>{_inline(text, True)}</p>")
        elif kind not in ("blank", "fence"):
            out.append(f"<{kind}>{_inline(text, True)}</{kind}>")
    if open_block:
        _close(out, open_block)
    return "\n".join(out) + "\n"


def markdown_to_text(markdown):
    """Convert basic Markdown to plain text (markup removed, list markers kept)."""
    lines, number = [], 0
    for kind, text in _blocks(markdown):
        number = number + 1 if kind == "ol" else 0
        if kind in ("pre", "fence"):
            if kind == "pre":
                lines.append(text)
            continue
        prefix = {"ul": "- ", "ol": f"{number}. "}.get(kind, "")
        lines.append(prefix + _inline(text, False))
    return "\n".join(lines).strip() + "\n"


def _is_inside(path):
    """True for a relative path that cannot leave its base folder."""
    return not Path(path).is_absolute() and ".." not in Path(path).parts


def _slug(title):
    return re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") or "printables"


def build_package(config_file, project_root, output_root=None):
    """Build the staging folder and zip archive from the config's `printables` section.

    Paths in `files` and `output_dir` resolve under the output root (override > FREECAD_TOOLS_OUTPUT_ROOT >
    config `output_root` > project root); `description` resolves under the project root.
    Returns the archive path. Raises ValueError for invalid config or missing artifacts.
    """
    if not config_file:
        raise ValueError("no config file found (pass one or add .freecad_tools/config.yml)")
    with open(config_file, encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}
    section = config.get("printables")
    if not isinstance(section, dict):
        raise ValueError(f"{config_file}: missing 'printables' section")
    if not isinstance(section.get("title"), str) or not section["title"]:
        raise ValueError("printables: 'title' is required and must be a string")
    patterns = section.get("files")
    if not isinstance(patterns, list) or not patterns:
        raise ValueError("printables: 'files' must be a non-empty list of glob patterns")
    for pattern in patterns:
        if not isinstance(pattern, str) or not _is_inside(pattern):
            raise ValueError(f"printables: 'files' pattern {pattern!r} must be a relative path without '..'")
    output_dir_name = section.get("output_dir", "printables")
    if not isinstance(output_dir_name, str) or not _is_inside(output_dir_name) or Path(output_dir_name) == Path("."):
        raise ValueError(f"printables: 'output_dir' {output_dir_name!r} must be a subfolder of the output root")
    description = section.get("description")
    if description is not None and not isinstance(description, str):
        raise ValueError("printables: 'description' must be a path string")
    for key in sorted(GENERATED_KEYS & section.keys()):
        raise ValueError(f"printables: '{key}' is written by this tool; remove it from the config")

    project_root = Path(project_root)
    out_base = project_root / (
        output_root or os.environ.get("FREECAD_TOOLS_OUTPUT_ROOT") or config.get("output_root") or ""
    )
    output_dir = out_base / output_dir_name
    staging = output_dir / _slug(section["title"])
    archive_path = staging.with_name(staging.name + ".zip")

    sources = []
    for pattern in patterns:
        # Skip our own staging folders and archives so a package never contains an earlier one.
        matches = sorted(p for p in out_base.glob(pattern) if p.is_file() and not p.is_relative_to(output_dir))
        if not matches:
            raise ValueError(
                f"printables: pattern '{pattern}' matched no files under {out_base} (run the export first)"
            )
        sources.extend(matches)

    targets = {}
    for src in sources:
        rel = f"{'images' if src.suffix.lower() in IMAGE_SUFFIXES else 'files'}/{src.name}"
        if rel in targets:
            raise ValueError(f"printables: two files would be staged as {rel}: {targets[rel]} and {src}")
        targets[rel] = src

    # Build all generated text before anything on disk changes.
    generated = {}
    metadata = {k: v for k, v in section.items() if k not in CONTROL_KEYS}
    metadata["files"] = [rel for rel in targets if rel.startswith("files/")]
    metadata["images"] = [rel for rel in targets if rel.startswith("images/")]
    if description:
        description_path = project_root / description
        if not description_path.is_file():
            raise ValueError(f"printables: description file not found: {description_path}")
        description_md = description_path.read_text(encoding="utf-8")
        generated["description.html"] = markdown_to_html(description_md)
        generated["description.txt"] = markdown_to_text(description_md)
        metadata["description_html"] = "description.html"
        metadata["description_text"] = "description.txt"
    generated[MARKER] = json.dumps(metadata, indent=2, default=str) + "\n"

    # Only replace output that an earlier run of this tool made (it has the marker file).
    previous_run = (staging / MARKER).is_file()
    if staging.exists() and not previous_run:
        raise ValueError(f"printables: {staging} exists and was not made by this tool; not deleting it")
    if archive_path.exists() and not previous_run:
        raise ValueError(f"printables: {archive_path} exists and was not made by this tool; not overwriting it")
    if staging.exists():
        shutil.rmtree(staging)
    for rel, src in targets.items():
        (staging / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, staging / rel)
    for name, text in generated.items():
        (staging / name).write_text(text, encoding="utf-8")

    archive = Path(shutil.make_archive(str(staging), "zip", root_dir=staging))
    logger.info(f"Printables package: {len(targets)} files staged in {staging}")
    logger.info(f"Printables archive: {archive}")
    return archive
