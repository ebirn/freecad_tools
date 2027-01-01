"""
freecad_diff.py - Readable text and diffs for FreeCAD documents (freecad-diff).

An .FCStd file is a zip archive, so git shows it as binary. This module reads its Document.xml and writes one text
block per object: properties, expressions, spreadsheet cells, sketch constraints and geometry. Data that changes
without an edit is left out: computed shapes, internal ids, float noise and absolute paths.

It needs only the standard library, no FreeCAD: git runs it for each file version, also on machines without FreeCAD.
"""

import argparse
import base64
import binascii
import difflib
import hashlib
import io
import logging
import math
import ntpath
import os
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

DECIMALS = 6
ANGLE_DECIMALS = 4  # an angle from a quaternion has less precision
MAX_VALUE = 300  # characters of one value
MAX_XML_BYTES = 512 * 1024 * 1024  # a larger Document.xml is refused: protection against zip bombs in CI
MAX_MARKDOWN = 60000  # characters; a GitHub comment holds 65536

# Computed by FreeCAD, or internal state of the file format.
SKIP_PROPERTIES = {
    "AddSubShape",
    "AttacherEngine",
    "AttacherType",
    "ExpressionEngine",
    "ExternalGeo",
    "ExternalTypes",
    "FullyConstrained",
    "InternalShape",
    "Label",
    "LinkPlacement",
    "PageResult",
    "SuppressedShape",
    "Uid",
    "Visibility",
    "VisibilityList",
    "cells",
    "columnWidths",
    "rowHeights",
}
SKIP_DOCUMENT_PROPERTIES = {
    "CreatedBy",
    "CreationDate",
    "FileName",
    "Id",
    "Label",
    "LastModifiedBy",
    "LastModifiedDate",
    "TipName",
    "Tip",
    "TransientDir",
    "Uid",
}
SKIP_ATTRIBUTES = {"count", "hash", "migrated", "shadow", "shadowed", "stamp"}
# Elements whose text belongs to the user: "1.50" must not become "1.5".
TEXT_ELEMENTS = {"String", "Item", "Enum", "Uuid"}

# Order of Sketcher::ConstraintType in FreeCAD.
CONSTRAINTS = (
    "None Coincident Horizontal Vertical Parallel Tangent Distance DistanceX DistanceY Angle Perpendicular Radius "
    "Equal PointOnObject Symmetric InternalAlignment SnellsLaw Block Diameter Weight"
).split()
CONSTRAINTS_WITH_VALUE = {"Distance", "DistanceX", "DistanceY", "Angle", "Radius", "SnellsLaw", "Diameter", "Weight"}
POINTS = {1: " start", 2: " end", 3: " center"}
NO_GEOMETRY = -2000

FLOAT = re.compile(r"[-+]?(\d+\.\d*|\.\d+|\d+(?=[eE]))([eE][-+]?\d+)?")
LONG_FLOAT = re.compile(r"(?<![\w.])\d+\.\d{7,}(?:[eE][-+]?\d+)?")
BREP_FLOAT = re.compile(rb"-?\d+\.\d+(?:[eE][-+]?\d+)?")
BREP_FLAGS = re.compile(rb"^[01]{7}\r?$", re.MULTILINE)  # state of a shape in memory
ABSOLUTE_FCSTD = re.compile(r"(?:[A-Za-z]:[\\/]|/)[^\"'<>|=\n]*[\\/]([^\"'<>|=\\/\n]+\.fcstd)", re.IGNORECASE)
GEOMETRY_LINE = re.compile(r"geometry (\d+): (\w+)")
DEFAULT_VALUE = re.compile(r"\w+ = (0|1|false|true|\(0, 0, 0\))")


class FcstdError(Exception):
    """The file is not a readable FreeCAD document."""


@dataclass
class FcObject:
    name: str
    type_id: str
    label: str
    lines: list = field(default_factory=list)

    def header(self):
        label = f' "{self.label}"' if self.label != self.name else ""
        return f"[{self.name}] {self.type_id}{label}"


# --- values ----------------------------------------------------------------


def _digest(data):
    return hashlib.sha256(data).hexdigest()[:10]


def _clean(text):
    """One printable line: control characters would break the diff or the terminal."""
    text = text.replace("\r\n", "\n").replace("\n", "\\n").replace("\t", "\\t")
    text = "".join(c if c.isprintable() else "?" for c in text)
    if len(text) > MAX_VALUE:
        text = f"{text[:120]}... ({len(text)} characters, #{_digest(text.encode())})"
    return text


def _number(value, decimals=DECIMALS):
    """Rounded without exponent and without -0. Text that is not a float stays as it is."""
    if isinstance(value, str):
        if not FLOAT.fullmatch(value):
            return value
        value = float(value)
    if not math.isfinite(value):
        return str(value)
    text = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _point(element, *keys):
    return "(" + ", ".join(_number(element.get(k, "0")) for k in keys) + ")"


def _expression(text):
    """FreeCAD 26.3 writes 0.20000000000000001 for 0.2. BOM sheets contain absolute document paths."""
    text = LONG_FLOAT.sub(lambda m: _number(m.group()), text)
    return _clean(ABSOLUTE_FCSTD.sub(r"\1", text))


def _rotation(x, y, z, angle):
    """Axis and angle in degrees. One rotation has one text, so the sign of a quaternion makes no difference."""
    length = math.sqrt(x * x + y * y + z * z)
    degrees = math.degrees(angle) % 360
    if length == 0 or _number(degrees, ANGLE_DECIMALS) in ("0", "360"):
        return ""
    axis = [c / length for c in (x, y, z)]
    if degrees > 180 + 10**-ANGLE_DECIMALS:
        degrees, axis = 360 - degrees, [-c for c in axis]
    elif abs(degrees - 180) <= 10**-ANGLE_DECIMALS:  # both directions of the axis are the same rotation
        first = next(c for c in axis if abs(c) > 10**-ANGLE_DECIMALS)
        axis = [c * math.copysign(1, first) for c in axis]
    return f"{_number(degrees, ANGLE_DECIMALS)} deg about ({', '.join(_number(c) for c in axis)})"


def _placement(element):
    q = [float(element.get(f"Q{i}", "0")) for i in range(4)]
    angle = 2 * math.atan2(math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2), q[3])
    return ", ".join(filter(None, [_point(element, "Px", "Py", "Pz"), _rotation(q[0], q[1], q[2], angle)]))


def _sub_element(name):
    """'Body.;g3;SKT.Edge1' to 'Body.Edge1': the part after ';' is an internal topological name."""
    if ";" not in name:
        return name
    return name.split(";", 1)[0] + name.rsplit(".", 1)[-1]


def _python_value(element):
    text = element.get("value") or ""
    if element.get("encoded") == "yes":
        try:
            text = base64.b64decode(text, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            text = f"#{_digest(text.encode())}"
    name = ".".join(filter(None, [element.get("module"), element.get("class")]))
    return " ".join(filter(None, [name, "" if text in ("null", "None") else text]))


class _Archive:
    def __init__(self, data):
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(data))
            info = self._zip.getinfo("Document.xml")
            if info.file_size > MAX_XML_BYTES:
                raise FcstdError(f"Document.xml has {info.file_size} bytes, more than the limit of {MAX_XML_BYTES}")
            xml = self._zip.read(info)
        except KeyError as error:
            raise FcstdError("not a FreeCAD document: the archive has no Document.xml") from error
        except (
            zipfile.BadZipFile,
            zipfile.LargeZipFile,
            EOFError,
            OSError,
            NotImplementedError,
            RuntimeError,
        ) as error:
            if data.startswith(b"version https://git-lfs"):
                raise FcstdError("this is a Git LFS pointer, not the FreeCAD document") from error
            raise FcstdError(f"not a readable FreeCAD document: {error}") from error
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:  # FreeCAD never writes them
            raise FcstdError("Document.xml declares a DTD")
        try:
            self.root = ET.fromstring(xml)
        except ET.ParseError as error:
            raise FcstdError(f"Document.xml is not valid XML: {error}") from error

    def digest(self, name):
        try:
            if self._zip.getinfo(name).file_size > MAX_XML_BYTES:
                return "too large"
            data = self._zip.read(name)
            if name.lower().endswith(".brp"):  # each save changes the last digits of the coordinates
                data = BREP_FLAGS.sub(b"", data)
                data = BREP_FLOAT.sub(lambda m: _number(m.group().decode()).encode(), data)
            return "#" + _digest(data)
        except Exception:  # a missing or damaged part must not hide the rest of the document
            return "missing"


# --- properties ------------------------------------------------------------


def _constraint_line(element):
    number = int(element.get("Type", "0"))
    kind = CONSTRAINTS[number] if 0 <= number < len(CONSTRAINTS) else f"type {number}"
    if element.get("ElementIds") is not None:
        ids = element.get("ElementIds").split()
        positions = (element.get("ElementPositions") or "").split()
    else:
        ids = [element.get(k, str(NO_GEOMETRY)) for k in ("First", "Second", "Third")]
        positions = [element.get(k, "0") for k in ("FirstPos", "SecondPos", "ThirdPos")]
    positions += ["0"] * (len(ids) - len(positions))
    used = []
    for geometry, position in zip(map(int, ids), map(int, positions), strict=False):
        if geometry == NO_GEOMETRY:
            continue
        if geometry in (-1, -2):
            used.append("origin" if position == 1 else "X axis" if geometry == -1 else "Y axis")
        else:
            name = f"external {-geometry - 3}" if geometry < 0 else str(geometry)
            used.append(name + POINTS.get(position, ""))
    text = f"constraint {kind}"
    if element.get("Name"):
        text += f' "{_clean(element.get("Name"))}"'
    if kind in CONSTRAINTS_WITH_VALUE:
        value = element.get("Value", "0")
        text += f" = {_number(math.degrees(float(value)))} deg" if kind == "Angle" else f" = {_number(value)}"
    text += f" on {', '.join(used)}" if used else ""
    text += " (reference)" if element.get("IsDriving") == "0" else ""
    return text + (" (inactive)" if element.get("IsActive") == "0" else "")


def _geometry_line(index, element):
    kind = element.get("type", "").rsplit("::Geom", 1)[-1]
    construction = False
    details = []
    for part in element:
        if part.tag == "Construction":
            construction = construction or part.get("value") == "1"
        elif part.tag == "GeoExtensions":
            for extension in part:
                flags = extension.get("geometryModeFlags")  # a bit set as text; bit 1 is "construction"
                construction = construction or bool(flags and flags[-2:-1] == "1")
        elif part.tag == "LineSegment":
            start, end = _point(part, "StartX", "StartY"), _point(part, "EndX", "EndY")
            details.append(f"{start} to {end}")
        elif part.tag in ("Circle", "ArcOfCircle"):
            details.append(f"center {_point(part, 'CenterX', 'CenterY')} radius {_number(part.get('Radius', '0'))}")
            if part.tag == "ArcOfCircle":
                angles = [_number(math.degrees(float(part.get(k, "0")))) for k in ("StartAngle", "EndAngle")]
                details.append(f"from {angles[0]} to {angles[1]} deg")
        elif part.tag == "GeomPoint":
            details.append(_point(part, "X", "Y"))
        else:
            for item in part.iter():
                details += [f"{k}={_number(v)}" for k, v in item.attrib.items()]
    return f"geometry {index}: {kind} {_clean(' '.join(details))}" + (" (construction)" if construction else "")


def _element_text(element, archive):
    tag, attributes = element.tag, element.attrib
    if tag == "PropertyPlacement":
        return _placement(element)
    if tag == "PropertyRotation":
        axis = [float(element.get(k, "0")) for k in ("Ox", "Oy", "Oz")]
        return _rotation(*axis, float(element.get("A", "0")))
    if tag == "PropertyVector":
        return _point(element, "valueX", "valueY", "valueZ")
    if tag == "Python":
        return _clean(_python_value(element))
    if tag in ("Link", "XLink", "LinkSub"):
        name = element.get("value") or element.get("obj") or element.get("name") or ""
        file = element.get("file") or ""
        subs = [element.get("sub")] + [s.get("value") for s in element if s.tag == "Sub"]
        subs = list(dict.fromkeys(_sub_element(s) for s in subs if s))
        return _clean(f"{file + '#' if file else ''}{name}{' (' + ', '.join(subs) + ')' if subs else ''}")
    if tag == "Item":
        return _clean(f"{element.get('key', '')}: {element.get('value', '')}")
    if set(attributes) == {"file"}:  # a list or a file that FreeCAD stores as its own part of the archive
        return f"file {archive.digest(attributes['file'])}" if attributes["file"] else ""
    keep = {k: v for k, v in attributes.items() if k not in SKIP_ATTRIBUTES}
    if tag not in TEXT_ELEMENTS:
        keep = {k: _number(v) for k, v in keep.items()}
    if set(keep) <= {"value", "v", "uuid"}:
        return _clean(" ".join(keep.values()))
    return _clean(" ".join(f"{k}={v}" for k, v in keep.items()))


def _enumeration(prop):
    index = int(next((e.get("value", "0") for e in prop.iter("Integer")), "0"))
    names = [e.get("value", "") for e in prop.iter("Enum")]
    return _clean(names[index]) if 0 <= index < len(names) else str(index)


def _constraint_lines(prop, expressions):
    """One line per constraint. Its expression is on the same line, because the constraint shows no index."""
    lines = []
    for index, element in enumerate(prop.iter("Constrain")):
        line = _constraint_line(element)
        for path in (f"Constraints[{index}]", f"Constraints.{element.get('Name')}"):
            if path in expressions:
                line += f" := {expressions.pop(path)}"
        lines.append(line)
    return lines


def _property_lines(prop, type_id, archive, expressions):
    name, kind = prop.get("name", ""), prop.get("type", "")
    if kind == "Sketcher::PropertyConstraintList":
        return _constraint_lines(prop, expressions)
    if name == "Geometry" and kind == "Part::PropertyGeometryList":
        return [_geometry_line(i, g) for i, g in enumerate(prop.iter("Geometry"))]
    if "Shape" in kind:
        # A Part::Feature without parameters, for example a STEP import, has no other data than its shape.
        if name == "Shape" and type_id == "Part::Feature":
            return [f"Shape = {archive.digest(p.get('file', ''))}" for p in prop.iter("Part")]
        return []
    if kind == "App::PropertyEnumeration":
        return [f"{name} = {_enumeration(prop)}"]
    if kind == "App::PropertyFile":  # the directory differs between computers
        return [f"{name} = {_clean(ntpath.basename(e.get('value')))}" for e in prop if e.get("value")]
    children = list(prop)
    if len(children) == 1 and children[0].tag == "String" and "<svg" in (children[0].get("value") or ""):
        return [f"{name} = SVG #{_digest(children[0].get('value').encode())}"]
    # A list: one line per entry, so that a diff shows the entry and not the whole list.
    if len(children) == 1 and len(children[0]) and children[0].tag not in ("LinkSub", "XLink"):
        return [f"{name}: {_element_text(e, archive)}" for e in children[0]]
    if len(children) == 1 and children[0].get("count") == "0" and children[0].tag not in ("LinkSub", "XLink"):
        return []
    value = ", ".join(_element_text(e, archive) for e in children)
    return [f"{name} = {value}"] if value else []  # empty properties differ only between FreeCAD versions


def _properties(parent):
    found = parent.find("Properties") if parent is not None else None
    return [p for p in found if p.tag == "Property"] if found is not None else []


def _object_lines(properties, type_id, archive):
    expressions = {}
    for prop in properties:
        if prop.get("name") == "ExpressionEngine":
            for item in prop.iter("Expression"):
                expressions[(item.get("path") or "").lstrip(".")] = _expression(item.get("expression") or "")
    lines = []
    for prop in sorted(properties, key=lambda p: p.get("name", "")):
        name = prop.get("name", "")
        # A property with an expression follows the expression. Its value is a result, not an edit.
        if name in SKIP_PROPERTIES or name in expressions or name.startswith(("_", "Cache_")):
            continue
        try:
            lines += _property_lines(prop, type_id, archive, expressions)
        except (ValueError, TypeError, OverflowError):
            lines.append(f"{name} = #{_digest(ET.tostring(prop))}")
    lines += [f"{path} := {text}" for path, text in sorted(expressions.items())]
    for prop in properties:
        if prop.get("name") == "cells":
            for cell in prop.iter("Cell"):
                alias = f" ({cell.get('alias')})" if cell.get("alias") else ""
                if cell.get("content") or alias:
                    lines.append(f"cell {cell.get('address')}{alias}: {_expression(cell.get('content') or '')}")
    return [_clean(line) if "\n" in line else line for line in lines]


def read_document(data):
    """Return {name: FcObject} for the bytes of an .FCStd file, the document itself first, then sorted by name."""
    archive = _Archive(data)
    root = archive.root
    objects = {}
    version = re.match(r"[\d.]+", root.get("ProgramVersion") or "")
    document = FcObject("Document", "FreeCAD " + (version.group().rstrip(".") if version else "?"), "Document")
    document.lines = _object_lines(
        [p for p in _properties(root) if p.get("name") not in SKIP_DOCUMENT_PROPERTIES], "", archive
    )
    types = {o.get("name"): o.get("type", "?") for o in root.findall("Objects/Object")}
    found = {}
    for element in root.findall("ObjectData/Object"):
        name, properties = element.get("name", "?"), _properties(element)
        label = next((p[0].get("value") for p in properties if p.get("name") == "Label" and len(p)), name)
        type_id = types.get(name, "?")
        found[name] = FcObject(
            _clean(name), _clean(type_id), _clean(label or ""), _object_lines(properties, type_id, archive)
        )
    objects[""] = document
    objects.update(sorted(found.items()))
    return objects


# --- output ----------------------------------------------------------------


def dump(data):
    """The whole document as text: input for git diff."""
    blocks = []
    for obj in read_document(data).values():
        blocks.append("\n".join([obj.header()] + [f"  {line}" for line in obj.lines]) + "\n")
    return "\n".join(blocks)


def _moved_geometry(removed, added):
    """Indices of geometry that only moved, else None."""
    old = [GEOMETRY_LINE.match(line) for line in removed]
    new = [GEOMETRY_LINE.match(line) for line in added]
    if not old or [m.groups() for m in old] != [m.groups() for m in new]:
        return None
    if [line.endswith("(construction)") for line in removed] != [line.endswith("(construction)") for line in added]:
        return None
    return [m.group(1) for m in old]


def _line_diff(old, new):
    """Changed lines only, as '- ...' and '+ ...'."""
    result = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag != "equal":
            result += [f"- {line}" for line in old[i1:i2]] + [f"+ {line}" for line in new[j1:j2]]
    return result


def _object_diff(old, new):
    def split(obj):
        geometry = [line for line in obj.lines if GEOMETRY_LINE.match(line)]
        return geometry, [line for line in obj.lines if not GEOMETRY_LINE.match(line)]

    (old_geometry, old_rest), (new_geometry, new_rest) = split(old), split(new)
    lines = _line_diff(old_rest, new_rest)
    if old.header() != new.header():
        lines = [f"- {old.header()}", f"+ {new.header()}"] + lines
    geometry = _line_diff(old_geometry, new_geometry)
    # A changed dimension moves the geometry of the sketch: that is a result, one line is enough.
    if lines and geometry:
        moved = _moved_geometry(
            [line[2:] for line in geometry if line.startswith("- ")],
            [line[2:] for line in geometry if line.startswith("+ ")],
        )
        if moved:
            geometry = [f"  moved geometry: {', '.join(moved)}"]
    return lines + geometry


@dataclass
class Diff:
    changed: int = 0
    added: int = 0
    removed: int = 0
    lines: list = field(default_factory=list)
    picture: str = ""  # path or address
    notes: list = field(default_factory=list)  # for bodies without a picture

    def summary(self):
        if not self.lines:
            return "No change in the model data."
        return f"Objects: {self.changed} changed, {self.added} added, {self.removed} removed."


def diff_documents(old, new):
    """Compare two results of read_document()."""
    result = Diff()
    names = [""] + sorted((set(old) | set(new)) - {""})
    for name in names:
        before, after = old.get(name), new.get(name)
        if before is None and after is None:
            continue
        if before is None:
            result.added += 1
            block = [f"+ {after.header()}"] + [f"+   {s}" for s in after.lines if not DEFAULT_VALUE.fullmatch(s)]
        elif after is None:
            result.removed += 1
            block = [f"- {before.header()}"]
        else:
            block = _object_diff(before, after)
            if not block:
                continue
            result.changed += name != ""
            block = [f"  {after.header()}"] + block
        if result.lines:
            result.lines.append("")
        result.lines += block
    return result


# --- git -------------------------------------------------------------------


def _git(*args, cwd=None):
    result = subprocess.run(["git", *args], capture_output=True, cwd=cwd, check=False)
    if result.returncode:
        raise FcstdError(f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def changed_files(base, head):
    """[(old path or None, new path or None)] of the .FCStd files that head changed since it left base."""
    fields = _git("diff", "--name-status", "-z", "-M", base, head, "--").decode(errors="surrogateescape").split("\0")
    files, i = [], 0
    while i < len(fields) and fields[i]:
        status = fields[i][0]
        if status in "RC":
            old, new, i = fields[i + 1], fields[i + 2], i + 3
        else:
            old = new = fields[i + 1]
            i += 2
        old, new = (None if status == "A" else old), (None if status == "D" else new)
        if (new or old).lower().endswith(".fcstd"):
            files.append((old, new))
    return files


def git_diffs(base, head, draw=None):
    """[(title, Diff or error text)] between the merge base of the two revisions and head.

    `draw(name, old bytes, new bytes, Diff)` adds the picture, if both versions exist.
    """
    for revision in (base, head):
        if revision.startswith("-"):
            raise FcstdError(f"not a revision: {revision}")
    start = _git("merge-base", base, head).decode().strip()
    results = []
    for old, new in changed_files(start, head):
        title = (new or old) if old == new or not (old and new) else f"{old} -> {new}"
        title = _clean(title.encode(errors="surrogateescape").decode(errors="replace"))
        title += " (new file)" if old is None else " (deleted)" if new is None else ""
        try:
            before = _git("cat-file", "blob", f"{start}:{old}") if old else None
            after = _git("cat-file", "blob", f"{head}:{new}") if new else None
            diff = diff_documents(*(read_document(data) if data else {} for data in (before, after)))
            if draw and before and after:
                draw(Path(new).stem, before, after, diff)
            results.append((title, diff))
        except FcstdError as error:
            results.append((title, f"Cannot compare this file: {error}"))
    return results


def format_text(results):
    parts = []
    for title, diff in results:
        if isinstance(diff, str):
            body = diff
        else:
            picture = [f"Picture: {diff.picture}"] * bool(diff.picture)
            body = "\n".join([diff.summary(), *picture, *diff.notes, "", *diff.lines]).rstrip()
        parts.append(f"=== {title}\n{body}\n")
    return "\n".join(parts) or "No .FCStd file changed.\n"


def _plain(text):
    """Text from a document that cannot make a link, a picture, a mention or HTML in Markdown."""
    return re.sub(r"([\\`*_{}\[\]()<>#!|~&@])", lambda m: f"&#{ord(m.group())};", text)


def format_markdown(results, limit=MAX_MARKDOWN):
    """For a job summary or a pull request comment. Output over the limit is cut, and the text says so."""
    parts = ["## FreeCAD changes\n"]
    if not results:
        parts.append("No `.FCStd` file changed.\n")
    budget = max(limit - 400 * (len(results) + 1), 0)
    for number, (title, diff) in enumerate(results):
        parts.append("### `" + title.replace("`", "'") + "`\n")
        if isinstance(diff, str):
            parts.append(diff + "\n")
            continue
        parts.append(diff.summary() + "\n")
        if diff.picture:
            parts.append(f"![Changed bodies of {_plain(title)}]({diff.picture})\n")
        if diff.notes:
            parts.append("\n".join(f"- {_plain(note)}" for note in diff.notes) + "\n")
        if not diff.lines:
            continue
        share = budget // (len(results) - number)
        shown, used = [], 0
        for line in diff.lines:
            used += len(line) + 1
            if used > share:
                break
            shown.append(line)
        budget -= min(used, share)
        longest = max((len(run) for line in shown for run in re.findall("`+", line)), default=0)
        fence = "`" * max(3, longest + 1)
        block = f"{fence}diff\n" + "\n".join(shown) + f"\n{fence}\n"
        if len(shown) > 60:
            block = f"<details>\n<summary>Show {len(shown)} lines</summary>\n\n{block}\n</details>\n"
        parts.append(block)
        if len(shown) < len(diff.lines):
            left = len(diff.lines) - len(shown)
            parts.append(f"{left} more lines are not shown. Run `freecad-diff --base <revision>` to see all.\n")
    return "\n".join(parts)


def _global_attributes_file():
    """The attributes file that git reads for all repositories of the user."""
    configured = subprocess.run(
        ["git", "config", "--global", "--type=path", "core.attributesFile"], capture_output=True, text=True, check=False
    ).stdout.strip()
    if configured:
        return Path(configured)
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "git" / "attributes"


def git_setup_target(all_repositories):
    """(scope option of git config, attributes file)"""
    if all_repositories:
        return "--global", _global_attributes_file()
    return "--local", Path(_git("rev-parse", "--show-toplevel").decode().strip()) / ".gitattributes"


def add_attribute(path, attribute, commit):
    """Add a line for .FCStd files to an attributes file, if the file does not use the attribute yet."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if attribute in text:
        return f"{path} already has {attribute}."
    separator = "" if not text or text.endswith("\n") else "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="") as file:
        file.write(f"{separator}*.[Ff][Cc][Ss][Tt][Dd] {attribute}\n")
    return f"Added {attribute} to {path}." + (" Commit this file." if commit else "")


def setup_git(all_repositories=False):
    """Register this command as a git diff driver, for one clone or for the user. Return the messages for the user."""
    scope, attributes = git_setup_target(all_repositories)
    command = [Path(sys.executable).as_posix(), Path(__file__).resolve().as_posix(), "--textconv"]
    _git("config", scope, "diff.freecad.textconv", " ".join(shlex.quote(c) for c in command))
    _git("config", scope, "diff.freecad.xfuncname", r"^(\[.*)$")
    where = "all your repositories" if all_repositories else "this clone"
    return [
        f"Set the git diff driver 'freecad' for {where}.",
        add_attribute(attributes, "diff=freecad", commit=not all_repositories),
    ]


# --- command line ----------------------------------------------------------


def _parser():
    parser = argparse.ArgumentParser(
        prog="freecad-diff",
        description="Show FreeCAD documents and their changes as text. Only --images needs FreeCAD.",
    )
    parser.add_argument("files", nargs="*", metavar="FILE", help="one file: print it as text; two files: compare them")
    parser.add_argument("--base", metavar="REV", help="compare the .FCStd files of --head with this git revision")
    parser.add_argument("--head", metavar="REV", default="HEAD", help="git revision for --base (default: HEAD)")
    parser.add_argument("--markdown", action="store_true", help="write the comparison as Markdown")
    parser.add_argument(
        "--images", metavar="FOLDER", help="also draw the changed bodies, one PNG per document (needs FreeCAD)"
    )
    parser.add_argument(
        "--colors",
        metavar="ADDED,REMOVED",
        help="colours for --images, as names or #rrggbb, for example blue,orange (default: green and red)",
    )
    parser.add_argument("--image-url", metavar="URL", help="for --markdown: the address of the image folder")
    parser.add_argument("--setup-git", action="store_true", help="make git use this tool in this repository")
    parser.add_argument(
        "--global", dest="all_repositories", action="store_true", help="--setup-git for all repositories"
    )
    parser.add_argument("--textconv", action="store_true", help="for git: as with one file, but never fail")
    return parser


def _drawer(args):
    """The function that draws the picture of one document into the folder --images."""
    if __package__:  # imported here: freecad-diff without --images needs only the standard library
        from . import freecad_visual
    else:
        import freecad_visual  # pylint: disable=import-error
    colors = freecad_visual.parse_colors(args.colors or freecad_visual.DEFAULT_COLORS)
    freecadcmd = freecad_visual.find_freecadcmd()
    used = set()

    def draw(stem, old, new, diff):
        name = stem = re.sub(r"[^\w.-]+", "_", stem, flags=re.ASCII).strip("._") or "document"
        while name.lower() in used:  # the same file name in two folders
            name = f"{stem}-{len(used) + 1}"
        used.add(name.lower())
        try:
            picture = freecad_visual.compare(old, new, Path(args.images) / f"{name}.png", colors, freecadcmd)
        except Exception as error:  # the text is still useful
            logger.warning("No picture of %s: %s", stem, error)
            diff.notes = [f"No picture: {error}"]
            return
        diff.notes = picture.notes
        if picture.path:
            diff.picture = f"{args.image_url.rstrip('/')}/{name}.png" if args.image_url else picture.path.as_posix()

    return draw


def _run(args, write):
    if args.setup_git:
        write("\n".join(setup_git(args.all_repositories)) + "\n")
        return 0
    draw = _drawer(args) if args.images else None
    if args.base:
        results = git_diffs(args.base, args.head, draw)
    elif len(args.files) == 1:
        try:
            write(dump(Path(args.files[0]).read_bytes()))
        except FcstdError as error:
            if not args.textconv:
                raise
            write(f"({error})\n")  # an error here would make git stop the whole diff or log
        return 0
    else:
        old, new = (Path(f).read_bytes() for f in args.files)
        diff = diff_documents(read_document(old), read_document(new))
        if draw:
            draw(Path(args.files[1]).stem, old, new, diff)
        results = [(f"{args.files[0]} -> {args.files[1]}", diff)]
    write(format_markdown(results) if args.markdown else format_text(results))
    return 0


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s", stream=sys.stderr)
    parser = _parser()
    args = parser.parse_args(argv)
    modes = [bool(args.files), bool(args.base), args.setup_git]
    if (
        sum(modes) != 1
        or len(args.files) > 2
        or (args.all_repositories and not args.setup_git)
        or (args.images and not args.base and len(args.files) != 2)
        or ((args.colors or args.image_url) and not args.images)
    ):
        parser.print_usage(sys.stderr)
        logger.error("Give one file, two files, --base REV or --setup-git.")
        return 2
    try:
        # Bytes, because the encoding of stdout on Windows cannot write every label.
        return _run(args, lambda text: (sys.stdout.buffer.write(text.encode("utf-8")), sys.stdout.flush()))
    except BrokenPipeError:
        return 0
    except (FcstdError, OSError) as error:
        logger.error("%s", error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
