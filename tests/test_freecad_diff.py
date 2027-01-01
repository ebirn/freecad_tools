#!/usr/bin/env python3
"""Tests for tools/freecad_diff.py. Needs git, no FreeCAD."""

import base64
import io
import math
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import freecad_diff as fd  # noqa: E402

FLOAT = "App::PropertyFloat"
PLACEMENT = "App::PropertyPlacement"
IDENTITY = {"Q0": 0, "Q1": 0, "Q2": 0, "Q3": 1}


def prop(name, kind, inner):
    return f'<Property name="{name}" type="{kind}">{inner}</Property>'


def number(name, value):
    return prop(name, FLOAT, f'<Float value="{value}"/>')


def text(name, value, kind="App::PropertyString"):
    return prop(name, kind, f"<String value={quoteattr(value)}/>")


def placement(**values):
    attributes = " ".join(f'{k}="{v}"' for k, v in ({"Px": 0, "Py": 0, "Pz": 0} | IDENTITY | values).items())
    return prop("Placement", PLACEMENT, f"<PropertyPlacement {attributes}/>")


def expressions(**paths):
    items = "".join(f'<Expression path="{k}" expression={quoteattr(v)}/>' for k, v in paths.items())
    return prop("ExpressionEngine", "App::PropertyExpressionEngine", f"<ExpressionEngine>{items}</ExpressionEngine>")


def fcstd(objects, document="", version="1.1.3R12345 (Git)", files=None, prefix=""):
    """An .FCStd file from {name: (type, properties)}."""
    declared = "".join(f'<Object name="{n}" type="{t}" id="{i}"/>' for i, (n, (t, _)) in enumerate(objects.items()))
    data = "".join(
        f'<Object name="{n}"><Properties>{"".join(p)}</Properties></Object>' for n, (_, p) in objects.items()
    )
    xml = (
        f'{prefix}<Document SchemaVersion="4" ProgramVersion="{version}"><Properties>{document}</Properties>'
        f"<Objects>{declared}</Objects><ObjectData>{data}</ObjectData></Document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Document.xml", xml)
        for name, content in (files or {}).items():
            archive.writestr(name, content)
    return buffer.getvalue()


def lines_of(*properties, type_id="Part::Box", files=None):
    return fd.read_document(fcstd({"Obj": (type_id, properties)}, files=files))["Obj"].lines


def diff_of(old, new, type_id="Part::Box"):
    return fd.diff_documents(
        fd.read_document(fcstd({"Obj": (type_id, old)})), fd.read_document(fcstd({"Obj": (type_id, new)}))
    )


# --- values ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        ("6.0000000000000000", "6"),
        ("0.1000000000000001", "0.1"),
        ("-0.0000000000100000", "0"),
        ("1234.5678", "1234.5678"),
        ("1e-07", "0"),
        ("0.0000010000000000", "0.000001"),
        ("inf", "inf"),
        ("4294967040", "4294967040"),
    ],
)
def test_number(raw, shown):
    assert fd._number(raw) == shown


def test_text_is_not_rounded():
    assert lines_of(text("Description", "1.50")) == ["Description = 1.50"]


def test_expression_noise_is_rounded():
    # FreeCAD 26.3 writes 0.2 like this
    line = lines_of(number("Length", 1), expressions(Length="Parameters.Wall + 0.20000000000000001"))
    assert line == ["Length := Parameters.Wall + 0.2"]


def test_quaternion_sign_makes_no_difference():
    half = math.sqrt(0.5)
    one = lines_of(placement(Pz=5, Q0=half, Q3=half))
    assert one == ["Placement = (0, 0, 5), 90 deg about (1, 0, 0)"]
    assert lines_of(placement(Pz=5, Q0=-half, Q3=-half)) == one


def test_half_turn_has_one_text():
    one = lines_of(placement(Q2=1, Q3=1e-9))
    assert one == ["Placement = (0, 0, 0), 180 deg about (0, 0, 1)"]
    assert lines_of(placement(Q2=-1, Q3=1e-9)) == one


def test_rotation_property():
    inner = f'<PropertyRotation A="{math.pi / 4}" Ox="0" Oy="0" Oz="1"/>'
    assert lines_of(prop("ExportRotation", "App::PropertyRotation", inner)) == [
        "ExportRotation = 45 deg about (0, 0, 1)"
    ]


def test_enumeration_shows_the_name():
    inner = '<Integer value="1" CustomEnum="true"/><CustomEnumList><Enum value="SO_239"/><Enum value="BNC"/></CustomEnumList>'
    assert lines_of(prop("Connector", "App::PropertyEnumeration", inner)) == ["Connector = BNC"]
    assert lines_of(prop("Mode", "App::PropertyEnumeration", '<Integer value="2"/>')) == ["Mode = 2"]


def test_links():
    sub = '<LinkSub value="Pad" count="2"><Sub value=";g3;SKT.Edge1" shadow="x"/><Sub value="Edge4"/></LinkSub>'
    assert lines_of(prop("Base", "App::PropertyLinkSub", sub)) == ["Base = Pad (Edge1, Edge4)"]
    external = '<XLink file="../Mast.FCStd" stamp="2026" name="Body"/>'
    assert lines_of(prop("Linked", "App::PropertyXLink", external)) == ["Linked = ../Mast.FCStd#Body"]
    group = '<LinkList count="2"><Link value="Sketch"/><Link value="Pad"/></LinkList>'
    assert lines_of(prop("Group", "App::PropertyLinkList", group)) == ["Group: Sketch", "Group: Pad"]


def test_directories_are_left_out():
    assert lines_of(text("Template", "/opt/FreeCAD/A4.svg", "App::PropertyFile")) == ["Template = A4.svg"]
    assert lines_of(text("Template", "C:\\FreeCAD\\A4.svg", "App::PropertyFile")) == ["Template = A4.svg"]
    cell = '<Cells Count="1"><Cell address="A1" content="/Users/me/My Quad/Quad.FCStd"/></Cells>'
    assert lines_of(prop("cells", "Spreadsheet::PropertySheet", cell)) == ["cell A1: Quad.FCStd"]


def test_cells_with_alias():
    cells = '<Cells><Cell address="B3" content="=15.7 mm" alias="diameter"/><Cell address="B4" style="bold"/></Cells>'
    assert lines_of(prop("cells", "Spreadsheet::PropertySheet", cells)) == ["cell B3 (diameter): =15.7 mm"]


def test_python_object_is_decoded_not_executed():
    value = base64.b64encode(b'{"a": 1}').decode()
    inner = f'<Python value="{value}" encoded="yes" module="draft" class="Array"/>'
    assert lines_of(prop("Proxy", "App::PropertyPythonObject", inner)) == ['Proxy = draft.Array {"a": 1}']
    broken = '<Python value="%%%" encoded="yes"/>'
    assert lines_of(prop("Proxy", "App::PropertyPythonObject", broken))[0].startswith("Proxy = #")


def test_long_text_and_newlines_stay_on_one_line():
    (line,) = lines_of(text("Note", "a\nb"))
    assert line == "Note = a\\nb"
    (line,) = lines_of(text("Note", "x" * 1000))
    assert len(line) < 200 and "1000 characters" in line


def test_svg_symbol_is_a_hash():
    (one,) = lines_of(text("Symbol", "<svg>1</svg>"))
    (two,) = lines_of(text("Symbol", "<svg>2</svg>"))
    assert one.startswith("Symbol = SVG #") and one != two


def test_list_in_its_own_file():
    stored = prop("ScaleList", "App::PropertyVectorList", '<VectorList file="ScaleList"/>')
    one = lines_of(stored, files={"ScaleList": b"1"})
    assert one != lines_of(stored, files={"ScaleList": b"2"})
    assert lines_of(stored) == ["ScaleList = file missing"]


def test_damaged_property_does_not_stop_the_dump():
    bad = prop("Placement", PLACEMENT, '<PropertyPlacement Q0="x" Q1="0" Q2="0" Q3="1"/>')
    lines = lines_of(bad, number("Length", 3))
    assert lines[0] == "Length = 3" and lines[1].startswith("Placement = #")


# --- shapes ----------------------------------------------------------------

SHAPE = prop("Shape", "Part::PropertyPartShape", '<Part file="Obj.Shape.brp"/>')


def test_computed_shapes_are_left_out():
    assert lines_of(SHAPE, files={"Obj.Shape.brp": b"1"}) == []


def test_imported_shape_shows_changes_but_no_noise():
    def shape(content):
        return lines_of(SHAPE, type_id="Part::Feature", files={"Obj.Shape.brp": content})

    one = shape(b"1 -0.16137103514809761 -0.00000000000000651")
    assert one[0].startswith("Shape = #")
    assert shape(b"1 -0.16137103514809767 0.00000000000000651") == one
    assert shape(b"1 -0.16237103514809761 0.00000000000000000") != one
    # FreeCAD changes the state flags of a part of the shape when it recomputes the document
    assert shape(b"Ve\n0100000\n+2") == shape(b"Ve\n1100000\n+2")


# --- sketches --------------------------------------------------------------


def constraint(kind, value=0, name="", ids="0 -2000 -2000", positions="0 0 0", extra=""):
    number_ = fd.CONSTRAINTS.index(kind)
    return f'<Constrain Name="{name}" Type="{number_}" Value="{value}" ElementIds="{ids}" ElementPositions="{positions}" {extra}/>'


def constraints(*items):
    return prop("Constraints", "Sketcher::PropertyConstraintList", f"<ConstraintList>{''.join(items)}</ConstraintList>")


def line_segment(x1, y1, x2, y2, construction=False):
    flags = "10" if construction else "00"
    return (
        f'<Geometry type="Part::GeomLineSegment"><GeoExtensions><GeoExtension geometryModeFlags="{flags}"/>'
        f'</GeoExtensions><LineSegment StartX="{x1}" StartY="{y1}" EndX="{x2}" EndY="{y2}"/>'
        '<Construction value="0"/></Geometry>'
    )


def geometry(*items):
    return prop("Geometry", "Part::PropertyGeometryList", f"<GeometryList>{''.join(items)}</GeometryList>")


def test_constraints():
    lines = lines_of(
        constraints(
            constraint("Distance", 5, "Width", "3 4 -2000", "1 2 0"),
            constraint("Angle", math.pi / 2, extra='IsDriving="0"'),
            constraint("Coincident", ids="1 -1 -2000", positions="3 1 0"),
            constraint("PointOnObject", ids="1 -2 -2000", positions="1 0 0", extra='IsActive="0"'),
            constraint("Equal", ids="1 -3"),
        )
    )
    assert lines == [
        'constraint Distance "Width" = 5 on 3 start, 4 end',
        "constraint Angle = 90 deg on 0 (reference)",
        "constraint Coincident on 1 center, origin",
        "constraint PointOnObject on 1 start, Y axis (inactive)",
        "constraint Equal on 1, external 0",
    ]


def test_old_constraint_format_and_unknown_type():
    old = (
        '<Constrain Name="" Type="11" Value="2" First="0" FirstPos="0" Second="-2000" SecondPos="0"/>'
        '<Constrain Name="" Type="99" Value="2" First="0"/>'
    )
    assert lines_of(constraints(old)) == ["constraint Radius = 2 on 0", "constraint type 99 on 0"]


def test_constraint_expression_is_on_the_constraint_line():
    paths = {"Constraints[0]": "P.a", "Constraints.Width": "P.b", "Length": "P.c"}
    lines = lines_of(constraints(constraint("Radius", 2), constraint("Distance", 3, "Width")), expressions(**paths))
    assert lines == [
        "constraint Radius = 2 on 0 := P.a",
        'constraint Distance "Width" = 3 on 0 := P.b',
        "Length := P.c",
    ]


def test_geometry():
    arc = (
        '<Geometry type="Part::GeomArcOfCircle"><ArcOfCircle CenterX="1" CenterY="2" CenterZ="0" Radius="3" '
        f'StartAngle="0" EndAngle="{math.pi}"/></Geometry>'
    )
    point = '<Geometry type="Part::GeomPoint"><GeomPoint X="1" Y="2" Z="0"/></Geometry>'
    ellipse = '<Geometry type="Part::GeomEllipse"><Ellipse MajorRadius="4.0"/></Geometry>'
    assert lines_of(geometry(line_segment(0, 0, 1, 0, construction=True), arc, point, ellipse)) == [
        "geometry 0: LineSegment (0, 0) to (1, 0) (construction)",
        "geometry 1: ArcOfCircle center (1, 2) radius 3 from 0 to 180 deg",
        "geometry 2: Point (1, 2)",
        "geometry 3: Ellipse MajorRadius=4",
    ]


def test_moved_geometry_is_one_line_if_a_constraint_changed():
    old = [constraints(constraint("Distance", 1)), geometry(line_segment(0, 0, 1, 0), line_segment(0, 0, 0, 1))]
    new = [constraints(constraint("Distance", 2)), geometry(line_segment(0, 0, 2, 0), line_segment(0, 0, 0, 1))]
    assert diff_of(old, new).lines == [
        "  [Obj] Part::Box",
        "- constraint Distance = 1 on 0",
        "+ constraint Distance = 2 on 0",
        "  moved geometry: 0",
    ]


@pytest.mark.parametrize("changed", [line_segment(0, 0, 2, 0), line_segment(0, 0, 1, 0, construction=True)])
def test_edited_geometry_is_shown(changed):
    diff = diff_of([geometry(line_segment(0, 0, 1, 0))], [geometry(changed)])
    assert sum(line.startswith(("- geometry 0", "+ geometry 0")) for line in diff.lines) == 2


def test_construction_change_is_shown_next_to_a_changed_constraint():
    old = [constraints(constraint("Distance", 1)), geometry(line_segment(0, 0, 1, 0))]
    new = [constraints(constraint("Distance", 2)), geometry(line_segment(0, 0, 1, 0, construction=True))]
    assert "+ geometry 0: LineSegment (0, 0) to (1, 0) (construction)" in diff_of(old, new).lines


# --- documents -------------------------------------------------------------


def test_dump():
    data = fcstd(
        {"Pad": ("PartDesign::Pad", [text("Label", "Sleeve"), number("Length", 6)]), "A": ("Part::Box", [])},
        document=text("Comment", "Quad") + text("LastModifiedDate", "today"),
    )
    assert fd.dump(data) == (
        '[Document] FreeCAD 1.1.3\n  Comment = Quad\n\n[A] Part::Box\n\n[Pad] PartDesign::Pad "Sleeve"\n  Length = 6\n'
    )


def test_order_and_ids_of_objects_make_no_difference():
    box, pad = ("Part::Box", [number("Length", 1)]), ("PartDesign::Pad", [number("Length", 2)])
    assert fd.dump(fcstd({"A": box, "B": pad})) == fd.dump(fcstd({"B": pad, "A": box}))


def test_diff_counts_and_lines():
    old = fd.read_document(
        fcstd({"Same": ("Part::Box", []), "Gone": ("Part::Box", [number("Length", 1)]), "Pad": ("P", [number("L", 4)])})
    )
    new_box = [number("Length", 3), number("Offset", 0), prop("Refine", "App::PropertyBool", '<Bool value="false"/>')]
    new = fd.read_document(
        fcstd({"Same": ("Part::Box", []), "New": ("Part::Box", new_box), "Pad": ("P", [number("L", 6)])})
    )
    diff = fd.diff_documents(old, new)
    assert diff.summary() == "Objects: 1 changed, 1 added, 1 removed."
    assert diff.lines == [
        "- [Gone] Part::Box",
        "",
        "+ [New] Part::Box",
        "+   Length = 3",
        "",
        "  [Pad] P",
        "- L = 4",
        "+ L = 6",
    ]


def test_label_and_version_changes_are_shown():
    old = fd.read_document(fcstd({"A": ("P", [])}))
    new = fd.read_document(fcstd({"A": ("P", [text("Label", "Clip")])}, version="26.3.0R1"))
    lines = fd.diff_documents(old, new).lines
    assert "- [Document] FreeCAD 1.1.3" in lines and "+ [Document] FreeCAD 26.3.0" in lines
    assert '+ [A] P "Clip"' in lines


def test_example_document(example_fcstd_file):
    text_ = fd.dump(example_fcstd_file.read_bytes())
    assert '[Body] PartDesign::Body "Cube"' in text_
    assert "/Users/" not in text_


# --- unreadable files ------------------------------------------------------


def _empty_zip():
    buffer = io.BytesIO()
    zipfile.ZipFile(buffer, "w").close()
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"text", "not a readable FreeCAD document"),
        (b"version https://git-lfs.github.com/spec/v1\n", "Git LFS pointer"),
        (_empty_zip(), "no Document.xml"),
        (fcstd({}, prefix="<broken"), "not valid XML"),
        (fcstd({}, prefix='<!DOCTYPE a [<!ENTITY b "c">]>'), "DTD"),
    ],
)
def test_unreadable_files(data, message):
    with pytest.raises(fd.FcstdError, match=message):
        fd.read_document(data)


def test_truncated_file():
    with pytest.raises(fd.FcstdError):
        fd.read_document((ROOT / "tests" / "corrupt_truncated.FCStd").read_bytes())


def test_too_large_document(monkeypatch):
    monkeypatch.setattr(fd, "MAX_XML_BYTES", 10)
    with pytest.raises(fd.FcstdError, match="limit"):
        fd.read_document(fcstd({}))


# --- markdown --------------------------------------------------------------


def test_markdown():
    diff = diff_of([number("Length", 4)], [number("Length", 6)])
    result = fd.format_markdown([("a`b.FCStd", diff), ("bad.FCStd", "Cannot compare"), ("same.FCStd", fd.Diff())])
    assert "### `a'b.FCStd`" in result
    assert "```diff\n  [Obj] Part::Box\n- Length = 4\n+ Length = 6\n```" in result
    assert "Cannot compare" in result and "No change in the model data." in result
    assert "No `.FCStd` file changed." in fd.format_markdown([])


def test_markdown_content_cannot_close_the_code_block():
    diff = diff_of([text("Note", "a")], [text("Note", "```` [x](http://example.org)")])
    assert "`````diff\n" in fd.format_markdown([("a", diff)])


def test_long_markdown_is_cut_and_says_so():
    long = fd.Diff(changed=1, lines=[f"+ line {i}" for i in range(5000)])
    result = fd.format_markdown([("a", long), ("b", long)], limit=20000)
    assert len(result) <= 20000
    assert result.count("more lines are not shown") == 2 and "<details>" in result


# --- git and command line --------------------------------------------------


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """main: Quad.FCStd and Old.FCStd. feature: Quad changed, Old renamed, New added. main has moved on."""
    # A git hook sets these for its children: without this, the test would write to the outer repository
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    root = tmp_path / "my repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.org")

    def commit(**files):
        for name, value in files.items():
            (root / f"{name}.FCStd").write_bytes(fcstd({"Pad": ("P", [number("Length", value)])}))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "change")

    commit(Quad=4, Old=1)
    git(root, "checkout", "-qb", "feature")
    git(root, "mv", "Old.FCStd", "Renamed.FCStd")
    (root / "notes.txt").write_text("x")
    commit(Quad=6, New=2)
    git(root, "checkout", "-q", "main")
    commit(Main=9)
    git(root, "checkout", "-q", "feature")
    monkeypatch.chdir(root)
    return root


def test_base_compares_with_the_merge_base(repo, capfdbinary):
    assert fd.main(["--base", "main"]) == 0
    out = capfdbinary.readouterr().out.decode()
    assert "=== Quad.FCStd\nObjects: 1 changed" in out and "- Length = 4\n+ Length = 6" in out
    assert "=== New.FCStd (new file)" in out
    assert "=== Old.FCStd -> Renamed.FCStd\nNo change in the model data." in out
    assert "Main.FCStd" not in out and "notes" not in out


def test_base_with_deleted_and_damaged_files(repo, capfdbinary):
    (repo / "Quad.FCStd").write_bytes(b"damaged")
    (repo / "New.FCStd").unlink()
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "damage")
    assert fd.main(["--base", "HEAD~1", "--markdown"]) == 0
    out = capfdbinary.readouterr().out.decode()
    assert "### `New.FCStd (deleted)`" in out
    assert "Cannot compare this file: not a readable FreeCAD document" in out


@pytest.mark.parametrize("revision", ["missing", "--output=x"])
def test_bad_revision(repo, revision, caplog):
    assert fd.main([f"--base={revision}"]) == 1
    assert not (repo / "x").exists()


def test_setup_makes_git_diff_readable(repo):
    fd.setup_git()
    messages = fd.setup_git()
    assert (repo / ".gitattributes").read_text().count("diff=freecad") == 1
    assert "already" in messages[1]
    out = git(repo, "diff", "main...feature", "--", "Quad.FCStd")
    assert "-  Length = 4" in out and "+  Length = 6" in out
    (repo / "Quad.FCStd").write_bytes(b"damaged")
    assert "+(not a readable FreeCAD document" in git(repo, "diff", "--", "Quad.FCStd")


@pytest.mark.parametrize("command", [["show"], ["log", "-p", "-1"], ["diff", "HEAD~1"]])
@pytest.mark.parametrize("name", ["Quad.FCStd", "Quad.FCstd", "Quad.fcstd", "sub/My Quad.FCSTD"])
def test_plain_git_commands_show_text(repo, name, command):
    path = repo / name
    path.parent.mkdir(exist_ok=True)
    fd.setup_git()
    for length in (4, 7):
        path.write_bytes(fcstd({"Pad": ("P", [number("Length", length)])}))
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", f"length {length}")
    assert "-  Length = 4\n+  Length = 7" in git(repo, *command)


@pytest.mark.parametrize("configured", [False, True])
def test_global_setup_works_without_a_change_in_the_repository(repo, tmp_path, monkeypatch, configured):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    attributes = tmp_path / "xdg" / "git" / "attributes"
    if configured:
        attributes = tmp_path / "my attributes"
        git(repo, "config", "--global", "core.attributesFile", str(attributes))
    assert fd.main(["--setup-git", "--global"]) == 0
    fd.setup_git(all_repositories=True)
    assert attributes.read_text() == "*.[Ff][Cc][Ss][Tt][Dd] diff=freecad\n"
    assert not (repo / ".gitattributes").exists()
    assert "+  Length = 6" in git(repo, "diff", "main...feature", "--", "Quad.FCStd")


def test_setup_keeps_existing_attributes(repo):
    (repo / ".gitattributes").write_text("*.FCStd binary")
    fd.setup_git()
    assert (repo / ".gitattributes").read_text().splitlines()[0] == "*.FCStd binary"
    assert "+  Length = 6" in git(repo, "diff", "main...feature", "--", "Quad.FCStd")


def test_one_and_two_files(repo, capfdbinary):
    assert fd.main(["Quad.FCStd"]) == 0
    assert capfdbinary.readouterr().out.decode() == fd.dump((repo / "Quad.FCStd").read_bytes())
    assert fd.main(["Quad.FCStd", "New.FCStd"]) == 0
    assert b"- Length = 6\n+ Length = 2" in capfdbinary.readouterr().out


def test_errors(tmp_path, capfdbinary):
    bad = tmp_path / "bad.FCStd"
    bad.write_bytes(b"x")
    assert fd.main([str(bad)]) == 1
    assert fd.main([str(tmp_path / "missing.FCStd")]) == 1
    assert capfdbinary.readouterr().out == b""
    assert fd.main(["--textconv", str(bad)]) == 0
    for arguments in ([], ["a", "b", "c"], ["a", "--base", "main"], ["a", "--global"]):
        assert fd.main(arguments) == 2


def test_runs_with_the_standard_library_only():
    # git runs the tool with any Python, and -S -I hides the packages of the virtual environment
    script = str(ROOT / "tools" / "freecad_diff.py")
    result = subprocess.run(
        [sys.executable, "-S", "-I", script, str(ROOT / "examples" / "example.FCStd")], capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert b"[Document] FreeCAD" in result.stdout
