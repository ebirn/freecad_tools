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


def _inline_html(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", text)


def _inline_text(text):
    return re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`", lambda m: next(g for g in m.groups() if g), text)


def _blocks(markdown):
    """Yield (kind, text) per line: kind is h1-h3, ul, ol, p or blank. Same subset as techdraw_pdf."""
    for line in markdown.splitlines():
        stripped = line.strip()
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


def markdown_to_html(markdown):
    """Convert basic Markdown (headings, lists, bold/italic/code) to HTML for the Printables editor."""
    out, open_list = [], None
    for kind, text in _blocks(markdown):
        if open_list and kind != open_list:
            out.append(f"</{open_list}>")
            open_list = None
        if kind in ("ul", "ol"):
            if not open_list:
                out.append(f"<{kind}>")
                open_list = kind
            out.append(f"<li>{_inline_html(text)}</li>")
        elif kind == "p":
            out.append(f"<p>{_inline_html(text)}</p>")
        elif kind != "blank":
            out.append(f"<{kind}>{_inline_html(text)}</{kind}>")
    if open_list:
        out.append(f"</{open_list}>")
    return "\n".join(out) + "\n"


def markdown_to_text(markdown):
    """Convert basic Markdown to plain text (markup removed, list markers kept)."""
    lines, number = [], 0
    for kind, text in _blocks(markdown):
        number = number + 1 if kind == "ol" else 0
        prefix = {"ul": "- ", "ol": f"{number}. "}.get(kind, "")
        lines.append(prefix + _inline_text(text))
    return "\n".join(lines).strip() + "\n"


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
    if not section.get("title"):
        raise ValueError("printables: 'title' is required")
    patterns = section.get("files")
    if not isinstance(patterns, list) or not patterns:
        raise ValueError("printables: 'files' must be a non-empty list of glob patterns")

    project_root = Path(project_root)
    out_base = project_root / (
        output_root or os.environ.get("FREECAD_TOOLS_OUTPUT_ROOT") or config.get("output_root") or ""
    )

    sources = []
    for pattern in patterns:
        matches = sorted(p for p in out_base.glob(pattern) if p.is_file())
        if not matches:
            raise ValueError(
                f"printables: pattern '{pattern}' matched no files under {out_base} (run the export first)"
            )
        sources.extend(matches)

    description_md = None
    if section.get("description"):
        description_path = project_root / section["description"]
        if not description_path.is_file():
            raise ValueError(f"printables: description file not found: {description_path}")
        description_md = description_path.read_text(encoding="utf-8")

    targets = {}
    for src in sources:
        rel = f"{'images' if src.suffix.lower() in IMAGE_SUFFIXES else 'files'}/{src.name}"
        if rel in targets:
            raise ValueError(f"printables: two files would be staged as {rel}: {targets[rel]} and {src}")
        targets[rel] = src

    output_dir = out_base / section.get("output_dir", "printables")
    staging = output_dir / _slug(section["title"])
    if staging.exists():
        shutil.rmtree(staging)
    for rel, src in targets.items():
        (staging / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, staging / rel)

    metadata = {k: v for k, v in section.items() if k not in CONTROL_KEYS}
    metadata["files"] = [rel for rel in targets if rel.startswith("files/")]
    metadata["images"] = [rel for rel in targets if rel.startswith("images/")]
    if description_md is not None:
        (staging / "description.html").write_text(markdown_to_html(description_md), encoding="utf-8")
        (staging / "description.txt").write_text(markdown_to_text(description_md), encoding="utf-8")
        metadata["description_html"] = "description.html"
        metadata["description_text"] = "description.txt"
    (staging / "printables_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    archive = Path(shutil.make_archive(str(staging), "zip", root_dir=staging))
    logger.info(f"Printables package: {len(targets)} files staged in {staging}")
    logger.info(f"Printables archive: {archive}")
    return archive
