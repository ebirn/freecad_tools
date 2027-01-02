#!/usr/bin/env python3
"""Tests for tools/freecad_merge.py. Needs git, no FreeCAD: a small script takes its place."""

import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import freecad_diff as fd  # noqa: E402
import freecad_merge as fm  # noqa: E402
from test_freecad_diff import expressions, fcstd, number, placement, prop, text  # noqa: E402

BOX = "Part::Box"
SKETCH = "Sketcher::SketchObject"
GROUP = "App::DocumentObjectGroup"


def integer(name, value):
    return prop(name, "App::PropertyEnumeration", f'<Integer value="{value}"/>')


def boolean(name, value):
    return prop(name, "App::PropertyBool", f'<Bool value="{value}"/>')


def link(name, target):
    return prop(name, "App::PropertyLink", f'<Link value="{target}"/>')


def links(name, *targets):
    items = "".join(f'<Link value="{t}"/>' for t in targets)
    return prop(name, "App::PropertyLinkList", f'<LinkList count="{len(targets)}">{items}</LinkList>')


def cells(**content):
    items = "".join(f'<Cell address="{k}" content="{v}"/>' for k, v in content.items())
    return prop("cells", "Spreadsheet::PropertySheet", f'<Cells Count="{len(content)}">{items}</Cells>')


def sketch(*values, name="", end=10, full="true"):
    """A sketch with one line and one distance constraint for each value."""
    constraints = "".join(
        f'<Constrain Name="{name}" Type="6" Value="{v}" First="0" FirstPos="1" Second="0" SecondPos="2" Third="-2000" '
        f'ThirdPos="0" IsDriving="1" IsActive="1"/>'
        for v in values
    )
    line = (
        '<Geometry type="Part::GeomLineSegment" id="1">'
        f'<LineSegment StartX="0" StartY="0" StartZ="0" EndX="{end}" EndY="0" EndZ="0"/>'
        '<Construction value="0"/></Geometry>'
    )
    return (
        prop("Constraints", "Sketcher::PropertyConstraintList", f"<ConstraintList>{constraints}</ConstraintList>"),
        prop("Geometry", "Part::PropertyGeometryList", f'<GeometryList count="1">{line}</GeometryList>'),
        boolean("FullyConstrained", full),
    )


def merged(base, ours, theirs, **files):
    """Merge three {name: (type, properties)}. Return the report and the lines of each object."""
    if not files:
        files = {"base": {}, "ours": {}, "theirs": {}}
    job = fm.Merge(
        fcstd(base, files=files["base"]), fcstd(ours, files=files["ours"]), fcstd(theirs, files=files["theirs"])
    )
    report = job.run()
    path = io.BytesIO()
    fm.write_document(path, job.ours.root, job.ours.gui, job.ours.files)
    objects = fd.read_document(path.getvalue())
    return report, {name: obj.lines for name, obj in objects.items() if name}


def merged_one(base, ours, theirs, kind=BOX):
    report, objects = merged(*({"Obj": (kind, p)} for p in (base, ours, theirs)))
    return report, objects["Obj"]


# --- properties ------------------------------------------------------------


def test_changes_of_both_sides():
    report, lines = merged_one(
        [number("Length", 1), number("Width", 1)],
        [number("Length", 2), number("Width", 1)],
        [number("Length", 1), number("Width", 3)],
    )
    assert lines == ["Length = 2", "Width = 3"]
    assert (report.changes, report.conflicts, report.touched) == (["set Obj.Width"], [], {"Obj"})


def test_same_change_on_both_sides():
    report, lines = merged_one([number("Length", 1)], [number("Length", 2)], [number("Length", "2.0000000000001")])
    assert lines == ["Length = 2"]
    assert not report.changes and not report.conflicts


def test_conflict_keeps_ours():
    report, lines = merged_one([number("Length", 1)], [number("Length", 2)], [number("Length", 3)])
    assert lines == ["Length = 2"]
    assert report.conflicts == ["Obj.Length: base Length = 1 | ours Length = 2 | theirs Length = 3"]


def test_added_and_removed_property():
    report, lines = merged_one([number("Old", 1)], [number("Old", 1), number("Mine", 1)], [number("New", 1)])
    assert lines == ["Mine = 1", "New = 1"]
    assert not report.conflicts
    report, _ = merged_one([number("Old", 1)], [number("Old", 2)], [])
    assert report.conflicts == ["Obj.Old: base Old = 1 | ours Old = 2 | theirs (none)"]


def test_expression_and_value_change_together():
    # theirs replaces the number by an expression
    report, lines = merged_one(
        [number("Length", 1)], [number("Length", 1)], [number("Length", 5), expressions(Length="A.b")]
    )
    assert lines == ["Length := A.b"]
    assert not report.conflicts
    report, lines = merged_one(
        [number("Length", 1)], [number("Length", 2)], [number("Length", 5), expressions(Length="A.b")]
    )
    assert lines == ["Length = 2"]
    assert len(report.conflicts) == 1


def test_expressions_of_different_properties():
    def obj(length, width):
        return [number("Length", 1), number("Width", 1), expressions(Length=length, Width=width)]

    report, lines = merged_one(obj("A.a", "A.b"), obj("A.x", "A.b"), obj("A.a", "A.y"))
    assert lines == ["Length := A.x", "Width := A.y"]
    assert not report.conflicts


def test_calculated_value_is_no_conflict():
    # the same expression has another result on each side
    def obj(value):
        return [number("Length", value), expressions(Length="A.b")]

    report, _ = merged_one(obj(1), obj(2), obj(3))
    assert not report.conflicts and not report.changes


def test_placement_with_a_driven_coordinate():
    drive = expressions(**{"Placement.Base.x": "A.b"})
    report, _ = merged_one([placement(Px=1), drive], [placement(Px=2), drive], [placement(Px=3), drive])
    assert not report.conflicts
    report, lines = merged_one([placement(Px=1), drive], [placement(Px=2), drive], [placement(Px=3, Pz=7), drive])
    assert not report.conflicts
    assert "7)" in "".join(lines)


@pytest.mark.parametrize(("mode", "conflicts"), [(0, 1), (3, 0)])
def test_placement_of_an_attached_object(mode, conflicts):
    sides = ([integer("MapMode", mode), placement(Px=x)] for x in (1, 2, 3))
    assert len(merged_one(*sides)[0].conflicts) == conflicts


def test_cells():
    sheet = "Spreadsheet::Sheet"
    report, lines = merged_one([cells(A1=1, B1=1, C1=1)], [cells(A1=2, B1=1, C1=1)], [cells(A1=1, B1=3)], sheet)
    assert lines == ["cell A1: 2", "cell B1: 3"]
    assert not report.conflicts
    report, _ = merged_one([cells(A1=1)], [cells(A1=2)], [cells(A1=3)], sheet)
    assert len(report.conflicts) == 1


def test_merge_does_not_change_calculated_values():
    """A value that an expression calculates stays in the file, also if the merge does not touch its object."""
    driven = (
        *sketch(20, name="Width"),
        expressions(**{"Constraints.Width": "Params.width"}),
        placement(Px=1),
    )
    box = (placement(Px=4, Py=5), expressions(**{"Placement.Base.x": "Params.width"}))
    both = {"Outline": (SKETCH, driven), "Plate": (BOX, box)}
    report, objects = merged(both, both, both)
    assert not report.changes and not report.conflicts
    assert any('"Width" = 20' in line for line in objects["Outline"])
    assert any("(4, 5, 0)" in line for line in objects["Plate"])


# --- sketches --------------------------------------------------------------


def test_sketch_of_theirs():
    report, lines = merged_one(sketch(5), [*sketch(5), number("Extra", 1)], sketch(6, end=12), SKETCH)
    assert report.changes == ["set sketch Obj"]
    assert not report.conflicts
    assert any("6" in line for line in lines) and "Extra = 1" in lines


def test_sketch_changed_on_both_sides():
    report, _ = merged_one(sketch(5, 6), sketch(7, 6), sketch(5, 8), SKETCH)
    assert report.conflicts == ["Obj: both sides changed this sketch"]


def test_named_constraint_with_an_expression():
    # The expression sets the first constraint. The second one is an edit of theirs, and it must not get lost.
    def obj(first, second):
        constraints, geometry, full = sketch(first, second)
        constraints = constraints.replace('Name=""', 'Name="Width"', 1)
        return [constraints, geometry, full, expressions(**{"Constraints.Width": "A.b"})]

    report, lines = merged_one(obj(1, 5), obj(2, 5), obj(1, 6), SKETCH)
    assert report.changes == ["set sketch Obj"] and not report.conflicts
    assert any("6" in line for line in lines)
    report, _ = merged_one(obj(1, 5), obj(2, 5), obj(3, 5), SKETCH)
    assert not report.changes and not report.conflicts


@pytest.mark.parametrize(("full", "conflicts"), [("true", 0), ("false", 1)])
def test_moved_line(full, conflicts):
    # In a fully constrained sketch, the solver moved the line. In a free sketch, it can be an edit.
    sides = (sketch(5, end=end, full=full) for end in (10, 11, 12))
    assert len(merged_one(*sides, SKETCH)[0].conflicts) == conflicts


# --- objects ---------------------------------------------------------------


def test_add_and_delete():
    base = {"A": (BOX, [number("Length", 1)]), "B": (BOX, [number("Length", 1)])}
    report, objects = merged(base, base | {"Mine": (BOX, [])}, {"A": base["A"], "New": (BOX, [number("Length", 9)])})
    assert set(objects) == {"A", "Mine", "New"}
    assert objects["New"] == ["Length = 9"]
    assert report.changes == ["delete B", "add New"] and not report.conflicts


def test_ids_and_counts_stay_correct():
    job = fm.Merge(fcstd({}), fcstd({"Mine": (BOX, [])}), fcstd({"New": (BOX, [])}))
    job.run()
    declared = [d for d in job.ours.declarations if d.tag == "Object"]
    assert len({d.get("id") for d in declared}) == 2
    assert job.ours.declarations.get("Count") == job.ours.data.get("Count") == "2"
    assert [d.get("name") for d in declared if d.get("Touched") == "1"] == ["New"]


def test_deleted_on_one_side_and_changed_on_the_other():
    old, new = {"A": (BOX, [number("L", 1)])}, {"A": (BOX, [number("L", 2)])}
    report, objects = merged(old, new, {})
    assert report.conflicts == ["A: changed in ours, deleted in theirs"] and "A" in objects
    assert merged(old, {}, new)[0].conflicts == ["A: deleted in ours, changed in theirs"]


def test_new_link_to_a_deleted_object():
    a = {"A": (BOX, [])}
    report, _ = merged(a, a | {"User": ("Part::Cut", [link("Base", "A")])}, {})
    assert report.conflicts == ["User: uses A, which the merge deleted"]


def test_same_automatic_name_on_both_sides():
    ours = {"Sketch012": (SKETCH, [text("Label", "Sketch012"), *sketch(5)])}
    theirs = {
        "Sketch012": (SKETCH, [text("Label", "Sketch012"), *sketch(8)]),
        "Pad": (
            "Part::Extrusion",
            [link("Base", "Sketch012"), number("Length", 1), expressions(Length="Sketch012.Constraints.A")],
        ),
    }
    report, objects = merged({}, ours, theirs)
    assert not report.conflicts
    assert set(objects) == {"Sketch012", "Sketch013", "Pad"}
    assert "Base = Sketch013" in objects["Pad"] and "Length := Sketch013.Constraints.A" in objects["Pad"]
    assert report.notes == ["both sides added Sketch012: the one of theirs is now Sketch013"]


def test_same_chosen_name_on_both_sides():
    report, objects = merged({}, {"Lid": (BOX, [number("L", 1)])}, {"Lid": (BOX, [number("L", 2)])})
    assert report.conflicts == ["Lid: added on both sides with different content"]
    assert objects["Lid"] == ["L = 1"]
    assert not merged({}, {"Lid": (BOX, [])}, {"Lid": (BOX, [])})[0].conflicts


def test_group_gets_the_objects_of_both_sides():
    def side(*names):
        return {"Group": (GROUP, [links("Group", *names)])} | {n: (BOX, []) for n in names}

    report, objects = merged(side("A", "B", "C"), side("A", "B", "C", "Mine"), side("A", "New", "C"))
    assert objects["Group"] == ["Group: A", "Group: New", "Group: C", "Group: Mine"]
    assert not report.conflicts
    report, _ = merged(side("A", "B"), side("B", "A"), side("A", "B", "New"))  # ours has another order
    assert len(report.conflicts) == 1


def test_note_for_edges_on_a_changed_model():
    edges = prop("Base", "App::PropertyLinkSub", '<LinkSub value="Box" count="1"><Sub value="Edge1"/></LinkSub>')
    more = edges.replace("Edge1", "Edge2")
    base = {"Box": (BOX, [number("L", 1)]), "Fillet": ("PartDesign::Fillet", [edges])}
    report, _ = merged(base, base | {"Box": (BOX, [number("L", 2)])}, base | {"Fillet": ("PartDesign::Fillet", [more])})
    assert not report.conflicts
    assert report.notes == ["Fillet: check the edges and faces that it uses, ours changed the model below them"]
    assert not merged(base, base, base | {"Fillet": ("PartDesign::Fillet", [more])})[0].notes


# --- files, view settings --------------------------------------------------


def test_files_with_the_same_name_on_both_sides():
    shape = prop("Data", "App::PropertyFileIncluded", '<FileIncluded file="Data.txt"/>')
    both = [
        fcstd(o, files={"Data.txt": c})
        for o, c in (
            ({}, b"none"),
            ({"Mine": (BOX, [shape])}, b"mine"),
            ({"New": (BOX, [shape])}, b"new"),
        )
    ]
    job = fm.Merge(*both)
    job.run()
    out = io.BytesIO()
    fm.write_document(out, job.ours.root, job.ours.gui, job.ours.files)
    with zipfile.ZipFile(out) as archive:
        assert archive.namelist() == ["Document.xml", "Data.txt", "m1_Data.txt"]  # the order of the XML
        assert (archive.read("Data.txt"), archive.read("m1_Data.txt")) == (b"mine", b"new")
        assert b'file="m1_Data.txt"' in archive.read("Document.xml")


def gui(**transparency):
    views = "".join(
        f'<ViewProvider name="{n}"><Properties>{integer("Transparency", v)}</Properties></ViewProvider>'
        for n, v in transparency.items()
    )
    return {"GuiDocument.xml": f'<Document><ViewProviderData Count="1">{views}</ViewProviderData></Document>'}


def test_view_settings_never_conflict():
    objects = {n: (BOX, []) for n in ("A", "B")}
    job = fm.Merge(
        fcstd(objects, files=gui(A=0, B=0)),
        fcstd(objects, files=gui(A=10, B=0)),
        fcstd(objects | {"C": (BOX, [])}, files=gui(A=20, B=30, C=40)),
    )
    report = job.run()
    values = {n: next(v.iter("Integer")).get("value") for n, v in job.ours.views().items()}
    assert values == {"A": "10", "B": "30", "C": "40"}
    assert not report.conflicts
    assert report.touched == {"C"}  # view settings need no recompute
    assert report.changes == ["add C", "set view settings of B"]
    assert report.notes == ["view settings changed on both sides, kept ours: A"]


def test_document_properties():
    sides = [
        fcstd({}, document=text("Comment", c) + text("License", x)) for c, x in (("a", "1"), ("b", "1"), ("c", "2"))
    ]
    report = fm.Merge(*sides).run()
    assert report.changes == ["set document License"]
    assert len(report.conflicts) == 1 and report.conflicts[0].startswith("document Comment: base")


# --- recompute -------------------------------------------------------------


@pytest.fixture
def fake_freecad(tmp_path):
    """Takes the place of freecadcmd: saves the job and copies the document, with one more property."""
    script = tmp_path / "freecadcmd"
    script.write_text(f"""#!{sys.executable}
import json, os, shutil
from pathlib import Path
job = json.loads(os.environ["FREECAD_TOOLS_RECOMPUTE"])
here = Path(__file__).parent
(here / "job.json").write_text(json.dumps(job))
mode = (here / "mode").read_text()
if mode == "crash":
    raise SystemExit("segmentation fault")
shutil.copyfile(job["source"], job["target"])
Path(job["result"]).write_text(json.dumps({{"failed": ["Pad: no shape"] if mode == "fail" else []}}))
""")
    script.chmod(0o755)
    (tmp_path / "mode").write_text("ok")
    return script


def three(tmp_path, values=(1, 1, 2)):
    paths = []
    for name, value in zip(("base", "ours", "theirs"), values, strict=True):
        path = tmp_path / f"{name}.FCStd"
        path.write_bytes(fcstd({"Pad": (BOX, [number("Length", value)])}, files=gui(Pad=value)))
        paths.append(str(path))
    return paths


def test_recompute_keeps_the_view_settings(tmp_path, fake_freecad, monkeypatch, capfd):
    monkeypatch.setenv("FREECAD_CMD", str(fake_freecad))
    out = tmp_path / "Quad.FCStd"
    assert fm.main([*three(tmp_path), "-o", str(out)]) == 0
    job = json.loads((tmp_path / "job.json").read_text())
    assert job["touched"] == ["Pad"]
    assert Path(job["source"]).name == "Quad.FCStd"  # a bill of materials shows this name
    assert "Length = 2" in fd.dump(out.read_bytes())
    with zipfile.ZipFile(out) as archive:
        assert b'value="2"' in archive.read("GuiDocument.xml")
    assert " 0 conflicts" in capfd.readouterr().err


@pytest.mark.parametrize(
    ("mode", "message"), [("crash", "segmentation fault"), ("fail", "Pad: no shape after the merge")]
)
def test_failed_recompute_is_a_conflict(tmp_path, fake_freecad, monkeypatch, capfd, mode, message):
    monkeypatch.setenv("FREECAD_CMD", str(fake_freecad))
    (tmp_path / "mode").write_text(mode)
    out = tmp_path / "out.FCStd"
    assert fm.main([*three(tmp_path), "-o", str(out)]) == 1
    assert message in capfd.readouterr().err
    assert "Length = 2" in fd.dump(out.read_bytes())


def test_without_freecad(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(fm.binary_discovery, "find_freecadcmd", lambda: None)
    out = str(tmp_path / "out.FCStd")
    assert fm.main([*three(tmp_path), "-o", out]) == 1
    assert "FreeCAD was not found" in capfd.readouterr().err
    assert fm.main([*three(tmp_path, (1, 2, 1)), "-o", out]) == 0  # nothing to calculate


# --- command line, git -----------------------------------------------------


def test_wrong_calls(tmp_path):
    paths = three(tmp_path)
    assert fm.main([]) == 2
    assert fm.main(paths) == 2
    assert fm.main([*paths[:2], "-o", "x"]) == 2
    assert fm.main([*paths, "-o", "x", "--global"]) == 2
    Path(paths[2]).write_bytes(b"damaged")
    assert fm.main([*paths, "-o", str(tmp_path / "x")]) == 2
    assert fm.main(["--driver", *paths, "Quad.FCStd"]) == 1
    assert "Length = 1" in fd.dump(Path(paths[1]).read_bytes())


@pytest.fixture
def repo(tmp_path, monkeypatch, fake_freecad):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("FREECAD_CMD", str(fake_freecad))
    root = tmp_path / "my repo"
    root.mkdir()
    monkeypatch.chdir(root)
    git("init", "-q", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    assert fm.main(["--setup-git"]) == 0
    return root


def git(*args):
    run = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return run.returncode, run.stdout + run.stderr


def commit(length, width):
    data = fcstd({"Pad": (BOX, [number("Length", length), number("Width", width)])})
    Path("My Quad.fcstd").write_bytes(data)
    git("add", "-A")
    assert git("commit", "-qm", "change")[0] == 0


@pytest.mark.parametrize(("length", "code"), [(1, 0), (3, 1)])
def test_git_merge(repo, length, code):
    commit(1, 1)
    git("checkout", "-qb", "feature")
    commit(length, 5)
    git("checkout", "-q", "main")
    commit(2, 1)
    result, output = git("merge", "feature", "-m", "merge")
    assert result == code, output
    text_of = fd.dump(Path("My Quad.fcstd").read_bytes())
    assert "Length = 2" in text_of and "Width = 5" in text_of
    status = git("status", "--short")[1]
    assert ("UU" in status) == bool(code)
    assert ("CONFLICT Pad.Length" in output) == bool(code)


def test_setup_twice_and_global(repo, tmp_path, monkeypatch):
    assert "already" in fm.setup_git()[-1]
    attributes = "*.[Ff][Cc][Ss][Tt][Dd] "
    assert Path(".gitattributes").read_text() == f"{attributes}diff=freecad\n{attributes}merge=freecad\n"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert fm.main(["--setup-git", "--global"]) == 0
    assert (tmp_path / "xdg" / "git" / "attributes").read_text().count("merge=freecad") == 1
    assert "--driver %O %A %B %P" in (tmp_path / "gitconfig").read_text()


def test_runs_as_a_script(tmp_path):
    command = [shutil.which("python3") or sys.executable, str(ROOT / "tools" / "freecad_merge.py")]
    run = subprocess.run(
        [*command, *three(tmp_path), "-o", str(tmp_path / "x.FCStd"), "--no-recompute"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 1 and "set Pad.Length" in run.stderr
