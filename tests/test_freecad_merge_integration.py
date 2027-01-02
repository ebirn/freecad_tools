#!/usr/bin/env python3
"""Merge tests with the real FreeCAD, on a model like the ones in real projects.

The model has PartDesign bodies, sketches with constraints, a spreadsheet, a link and a drawing page. Each test makes two
edits in two copies and merges them. The result must equal one document that got both edits in FreeCAD: freecad-diff finds
no difference, and each shape has the same size.

Run with freecadcmd: see `make test-integration`.
"""

import itertools
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import freecad_diff as fd  # noqa: E402
import freecad_merge as fm  # noqa: E402
from binary_discovery import find_freecadcmd  # noqa: E402
from test_fc_export_integration import skip_if_no_freecad  # noqa: E402

pytestmark = skip_if_no_freecad


def rectangle(body, name, width, depth, at=(0, 0)):
    """A fully constrained sketch. The constraints Width and Depth have names, as in a model that uses expressions."""
    import FreeCAD
    import Part
    import Sketcher

    sketch = body.newObject("Sketcher::SketchObject", name)
    x, y = at
    corners = [FreeCAD.Vector(*p) for p in ((x, y), (x + width, y), (x + width, y + depth), (x, y + depth))]
    for start, end in zip(corners, corners[1:] + corners[:1], strict=True):
        sketch.addGeometry(Part.LineSegment(start, end), False)
    for line in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", line, 2, (line + 1) % 4, 1))
        sketch.addConstraint(Sketcher.Constraint("Vertical" if line % 2 else "Horizontal", line))
    for kind, value, label in (
        ("DistanceX", x, "Left"),
        ("DistanceY", y, "Front"),
    ):
        if value:
            index = sketch.addConstraint(Sketcher.Constraint(kind, -1, 1, 0, 1, value))
            sketch.renameConstraint(index, label)
        elif kind == "DistanceX":
            sketch.addConstraint(Sketcher.Constraint("PointOnObject", 0, 1, -2))
        else:
            sketch.addConstraint(Sketcher.Constraint("PointOnObject", 0, 1, -1))
    for line, kind, value, label in ((0, "DistanceX", width, "Width"), (1, "DistanceY", depth, "Depth")):
        sketch.renameConstraint(sketch.addConstraint(Sketcher.Constraint(kind, line, 1, line, 2, value)), label)
    return sketch


def feature(body, kind, name, sketch, length):
    made = body.newObject(f"PartDesign::{kind}", name)
    made.Profile = sketch
    made.Length = length
    sketch.Visibility = False
    return made


def build(doc):
    sheet = doc.addObject("Spreadsheet::Sheet", "Params")
    for cell, (name, value) in zip(("1", "2", "3"), (("tube", 16), ("wall", 2), ("height", 30)), strict=True):
        sheet.set("A" + cell, name)
        sheet.set("B" + cell, str(value))
        sheet.setAlias("B" + cell, name)
    doc.recompute()

    clamp = doc.addObject("PartDesign::Body", "Clamp")
    outline = rectangle(clamp, "ClampOutline", 20, 24)
    outline.setExpression("Constraints.Width", "Params.tube + 2 * Params.wall")
    feature(clamp, "Pad", "ClampPad", outline, 30).setExpression("Length", "Params.height")
    opening = rectangle(clamp, "ClampOpening", 8, 10, at=(5, 6))
    pocket = feature(clamp, "Pocket", "ClampPocket", opening, 12)
    pocket.Reversed = True

    lid = doc.addObject("PartDesign::Body", "Lid")
    feature(lid, "Pad", "LidPad", rectangle(lid, "LidOutline", 20, 24), 3).setExpression("Length", "Params.wall * 1.5")
    lid.Placement.Base.x = 40
    copy = doc.addObject("App::Link", "LidCopy")
    copy.LinkedObject = lid
    copy.Placement.Base.y = 50

    block = doc.addObject("Part::Box", "Spacer")
    block.Length, block.Width, block.Height = 5, 6, 7
    block.Placement.Base.z = 60
    parts = doc.addObject("App::DocumentObjectGroup", "Parts")
    parts.Group = [block]

    page = doc.addObject("TechDraw::DrawPage", "Sheet")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    note = doc.addObject("TechDraw::DrawViewAnnotation", "Note")
    note.Text = ["Print without support"]
    page.addView(note)


def add_pocket(doc):
    feature(doc.Lid, "Pocket", "LidSlot", rectangle(doc.Lid, "LidSlotOutline", 4, 5, at=(3, 4)), 2).Reversed = True


def add_body(doc):
    body = doc.addObject("PartDesign::Body", "Clip")
    feature(body, "Pad", "ClipPad", rectangle(body, "ClipOutline", 6, 7), 8).setExpression(
        "Length", "Params.height / 2"
    )
    body.Placement.Base.y = -30


def add_to_group(doc):
    ball = doc.addObject("Part::Sphere", "Ball")
    ball.Radius = 4
    doc.Parts.addObject(ball)


def sketch_line(doc):
    """Change the geometry of a sketch: a second, smaller opening in the same profile."""
    import FreeCAD
    import Part

    doc.ClampOpening.addGeometry(Part.Circle(FreeCAD.Vector(16, 12, 0), FreeCAD.Vector(0, 0, 1), 1.5), False)


# Two edits of different rows must not disturb each other, whatever side makes them
EDITS = {
    "cell": lambda doc: doc.Params.set("B1", "18"),
    "cell of another feature": lambda doc: doc.Params.set("B3", "35"),
    "new cell": lambda doc: (doc.Params.set("A4", "gap"), doc.Params.set("B4", "=wall * 2")),
    "constraint": lambda doc: doc.ClampOutline.setDatum("Depth", 26),
    "sketch geometry": sketch_line,
    "feature": lambda doc: setattr(doc.ClampPocket, "Length", 15),
    "feature in a body": add_pocket,
    "new body": add_body,
    "object in a group": add_to_group,
    "position": lambda doc: setattr(doc.Clamp, "Placement", _turned(7, 0, 3)),
    "link": lambda doc: setattr(doc.LidCopy.Placement.Base, "y", 80),
    "label": lambda doc: setattr(doc.Lid, "Label", "Cover"),
    "deleted object": lambda doc: doc.removeObject("Spacer"),
    "drawing": lambda doc: (setattr(doc.Note, "Text", ["Print with support"]), setattr(doc.Note, "X", 50)),
    "expression": lambda doc: doc.LidPad.setExpression("Length", "Params.wall * 2"),
}


def _turned(x, y, z):
    import FreeCAD

    return FreeCAD.Placement(FreeCAD.Vector(x, y, z), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 30))


def save(path, *edits):
    """Build the model, recompute it, and make each edit as a user does: edit, recompute, save."""
    import FreeCAD

    doc = FreeCAD.newDocument("MergeModel")
    try:
        build(doc)
        doc.recompute()
        for edit in edits:
            edit(doc)
            doc.recompute()
        broken = [o.Name for o in doc.Objects if not o.isValid()]
        assert not broken, f"the test model is broken: {broken}"
        doc.saveAs(str(path))
    finally:
        FreeCAD.closeDocument(doc.Name)
    return path


def shapes(path):
    """The size and position of each shape in a file, and the objects that FreeCAD cannot calculate."""
    import FreeCAD

    doc = FreeCAD.openDocument(str(path))
    try:
        found = {}
        for obj in doc.Objects:
            shape = getattr(obj, "Shape", None)
            if shape is None or obj.TypeId.startswith("App::"):
                continue
            box = shape.BoundBox
            sizes = (
                shape.Volume,
                shape.Area,
                len(shape.Faces),
                box.XMin,
                box.XMax,
                box.YMin,
                box.YMax,
                box.ZMin,
                box.ZMax,
            )
            found[obj.Name] = [round(v, 4) for v in sizes] if shape.Faces else len(shape.Edges)
        doc.recompute(None, True)
        return found, [o.Name for o in doc.Objects if not o.isValid()]
    finally:
        FreeCAD.closeDocument(doc.Name)


def differences(one, other):
    """The objects that differ in freecad-diff, in any order of the objects."""
    first, second = (
        {n: sorted(o.lines) for n, o in fd.read_document(p.read_bytes()).items() if n} for p in (one, other)
    )
    return {
        name: sorted(set(first.get(name, ["missing"])) ^ set(second.get(name, ["missing"])))
        for name in first.keys() | second.keys()
        if first.get(name) != second.get(name)
    }


@pytest.fixture(scope="module")
def versions(tmp_path_factory):
    """The base and one file for each edit. Saved once, because the tests only read them."""
    folder = tmp_path_factory.mktemp("versions")
    files = {name: save(folder / f"{i}.FCStd", edit) for i, (name, edit) in enumerate(EDITS.items())}
    return {**files, "base": save(folder / "base.FCStd")}


def check(versions, tmp_path, ours, theirs):
    target, report = merged(versions["base"], versions[ours], versions[theirs], tmp_path)
    assert report.conflicts == []
    equals(target, save(tmp_path / "expected.FCStd", EDITS[ours], EDITS[theirs]))


def merged(base, ours, theirs, tmp_path):
    target = tmp_path / "merged.FCStd"
    return target, fm.merge(*(p.read_bytes() for p in (base, ours, theirs)), str(target), str(find_freecadcmd()))


def equals(target, expected):
    assert differences(target, expected) == {}
    (found, broken), (wanted, _) = shapes(target), shapes(expected)
    assert broken == []
    assert found == wanted


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [pair if i % 2 else pair[::-1] for i, pair in enumerate(itertools.combinations(EDITS, 2))],
)
def test_two_edits_equal_both_edits_in_freecad(versions, tmp_path, ours, theirs):
    check(versions, tmp_path, ours, theirs)


def merge_edits(versions, tmp_path, ours, theirs):
    files = (versions["base"], save(tmp_path / "ours.FCStd", ours), save(tmp_path / "theirs.FCStd", theirs))
    return merged(*files, tmp_path)


@pytest.mark.parametrize("swap", [False, True])
def test_edits_of_the_same_object(versions, tmp_path, swap):
    """One side moves the parts, the other side changes their size."""

    def move(doc):
        doc.Spacer.Placement = _turned(1, 2, 3)
        doc.Lid.Placement = _turned(4, 5, 6)
        doc.ClampOutline.Label = "Outline"

    def resize(doc):
        doc.Spacer.Length = 12
        doc.LidOutline.setDatum("Depth", 30)
        doc.ClampOutline.setDatum("Depth", 30)

    edits = (resize, move) if swap else (move, resize)
    target, report = merge_edits(versions, tmp_path, *edits)
    assert report.conflicts == []
    equals(target, save(tmp_path / "expected.FCStd", *edits))


@pytest.mark.parametrize("swap", [False, True])
def test_imported_shape_replaced_and_moved(tmp_path, swap):
    """An imported shape contains its position, so this is a conflict, and the file has all of ours."""
    import FreeCAD
    import Part

    def imported(name, length, x):
        doc = FreeCAD.newDocument("Import")
        try:
            part = doc.addObject("Part::Feature", "Connector")
            part.Shape = Part.makeBox(length, 2, 3)
            part.Placement.Base.x = x
            doc.recompute()
            doc.saveAs(str(tmp_path / name))
        finally:
            FreeCAD.closeDocument(doc.Name)
        return tmp_path / name

    base, *sides = (
        imported("base.FCStd", 1, 0),
        imported("replaced.FCStd", 5, 0),
        imported("moved.FCStd", 1, 9),
    )
    ours, theirs = sides[::-1] if swap else sides
    target, report = merged(base, ours, theirs, tmp_path)
    assert len(report.conflicts) == 1 and report.conflicts[0].startswith("Connector.Placement and Shape: ")
    equals(target, ours)
    target, report = merged(base, base, theirs, tmp_path)
    assert report.conflicts == []
    equals(target, theirs)


def test_conflict_keeps_ours_and_the_other_edits(versions, tmp_path):
    def ours(doc):
        doc.Params.set("B1", "18")

    def theirs(doc):
        doc.Params.set("B1", "25")
        doc.Params.set("B3", "40")

    target, report = merge_edits(versions, tmp_path, ours, theirs)
    assert len(report.conflicts) == 1 and report.conflicts[0].startswith("Params.cell B1: ")
    equals(target, save(tmp_path / "expected.FCStd", ours, lambda doc: doc.Params.set("B3", "40")))


def test_both_sides_change_one_sketch(versions, tmp_path):
    target, report = merge_edits(
        versions,
        tmp_path,
        lambda doc: doc.ClampOutline.setDatum("Depth", 26),
        lambda doc: doc.ClampOutline.setDatum("Depth", 28),
    )
    assert report.conflicts == ["ClampOutline: both sides changed this sketch"]
    equals(target, versions["constraint"])


def test_both_sides_add_a_feature_to_one_body(versions, tmp_path):
    """PartDesign features are a chain, so the merge cannot know the order: it must say so."""

    def slot(name, at):
        def edit(doc):
            sketch = rectangle(doc.Lid, f"{name}Outline", 3, 3, at=at)
            feature(doc.Lid, "Pocket", name, sketch, 2).Reversed = True

        return edit

    target, report = merge_edits(versions, tmp_path, slot("SlotA", (2, 2)), slot("SlotB", (9, 9)))
    assert any("Lid.Tip" in line for line in report.conflicts), report


def test_deleted_and_changed(versions, tmp_path):
    target, report = merge_edits(
        versions, tmp_path, lambda doc: setattr(doc.Spacer, "Length", 9), lambda doc: doc.removeObject("Spacer")
    )
    assert report.conflicts == ["Spacer: changed in ours, deleted in theirs"]
    assert "Spacer" in shapes(target)[0]


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_git_merge_with_freecad(versions, tmp_path, monkeypatch):
    """The whole way: git starts the merge driver, the driver starts FreeCAD, and git commits the result."""
    repository = tmp_path / "project"
    repository.mkdir()
    for name in list(os.environ):
        if name.startswith("GIT_") or name in ("PYTHONHOME", "PYTHONPATH"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))

    def run(*command):
        done = subprocess.run(command, cwd=repository, capture_output=True, text=True, check=False, timeout=120)
        assert done.returncode == 0, done.stdout + done.stderr

    def commit(version):
        shutil.copyfile(versions[version], repository / "Model.FCStd")
        run("git", "add", "-A")
        run("git", "commit", "-qm", version)

    run("git", "init", "-q", "-b", "main")
    for key, value in (("user.name", "Test"), ("user.email", "test@example.org"), ("commit.gpgsign", "false")):
        run("git", "config", key, value)
    run(shutil.which("python3"), str(ROOT / "tools" / "freecad_merge.py"), "--setup-git")
    commit("base")
    run("git", "checkout", "-qb", "feature")
    commit("cell")
    run("git", "checkout", "-q", "main")
    commit("new body")
    run("git", "merge", "feature", "-m", "merge")
    equals(repository / "Model.FCStd", save(tmp_path / "expected.FCStd", EDITS["new body"], EDITS["cell"]))
