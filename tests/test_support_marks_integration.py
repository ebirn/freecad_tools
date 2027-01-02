#!/usr/bin/env python3
"""Integration tests for support marks: helper bodies with SupportFor. They need FreeCAD."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_fc_export_integration import fc_export, skip_if_no_freecad  # noqa: E402

pytestmark = skip_if_no_freecad


@pytest.fixture
def doc():
    """A 'T': a 10 x 10 x 10 foot under a 50 x 10 x 5 bar, so the bar hangs over 20 mm on both sides."""
    import FreeCAD

    doc = FreeCAD.newDocument("SupportMarks")
    foot = _box(doc, "Foot", (10, 10, 10), (20, 0, 0))
    bar = _box(doc, "Bar", (50, 10, 5), (0, 0, 10))
    part = doc.addObject("Part::Fuse", "Tee")
    part.Base, part.Tool = foot, bar
    doc.recompute()
    yield doc
    FreeCAD.closeDocument(doc.Name)


def _box(doc, name, size, position):
    import FreeCAD

    box = doc.addObject("Part::Box", name)
    box.Length, box.Width, box.Height = size
    box.Placement.Base = FreeCAD.Vector(*position)
    return box


def _mark(doc, name, size, position, link="App::PropertyLink"):
    mark = _box(doc, name, size, position)
    mark.addProperty(link, "SupportFor", "freecad_tools")
    mark.SupportFor = doc.Tee
    doc.recompute()
    return mark


def _export(doc, tmp_path, bodies=("Tee",)):
    """Run the FreeCAD side of the export. Return, per body, [(centre, normal, area)] of the marked facets and the mesh."""
    import Mesh

    output = tmp_path / "out.3mf"
    results = []

    def read_config(command, **_):
        for item in json.loads(Path(command[-1]).read_text())["stl_files"]:
            mesh = Mesh.Mesh(item["path"])
            facets = [mesh.Facets[i] for i in item.get("support_triangles", [])]
            results.append(([(f.InCircle[0], f.Normal, f.Area) for f in facets], mesh))
        output.write_text("3mf")
        return MagicMock(returncode=0, stdout="", stderr="")

    with patch("fc_export.subprocess.run", side_effect=read_config):
        assert fc_export.export_bodies_to_3mf_with_template(doc, list(bodies), str(output), export_name="T") is True
    return results


def _area(facets):
    return sum(area for _, _, area in facets)


def test_marks_the_overhang_inside_the_helper_only(doc, tmp_path):
    """The helper ends in the middle of the face: the face is split at its border."""
    _mark(doc, "Mark", (12, 20, 12), (-1, -5, 0))
    [(facets, mesh)] = _export(doc, tmp_path)
    assert _area(facets) == pytest.approx(11 * 10)
    assert all(normal.z == pytest.approx(-1) and centre.x < 11 for centre, normal, _ in facets)
    assert mesh.isSolid()
    assert mesh.Volume == pytest.approx(doc.Tee.Shape.Volume)


def test_helper_that_only_touches_the_face_marks_it(doc, tmp_path):
    _mark(doc, "Mark", (15, 10, 10), (0, 0, 0))
    [(facets, mesh)] = _export(doc, tmp_path)
    assert _area(facets) == pytest.approx(15 * 10)
    assert mesh.isSolid()


def test_several_marks_and_the_face_on_the_bed(doc, tmp_path):
    """A helper around the whole part marks both overhangs, but not the face on the print bed."""
    _mark(doc, "Left", (20, 10, 11), (0, 0, 0))
    _mark(doc, "All", (60, 20, 20), (-5, -5, -1))
    [(facets, _)] = _export(doc, tmp_path)
    assert _area(facets) == pytest.approx(2 * 20 * 10)


def test_rotation_decides_which_faces_point_down(doc, tmp_path):
    """Turned upside down, the bar lies on the bed and nothing hangs over."""
    _mark(doc, "All", (60, 20, 20), (-5, -5, -1))
    upright, turned, side = _export(
        doc, tmp_path, ["Tee", {"body": "Tee", "rotation": [180, 0, 0]}, {"body": "Tee", "rotation": [0, 90, 0]}]
    )
    assert _area(upright[0]) == pytest.approx(400)
    assert turned[0] == []
    # On its side, the foot hangs over: its face at the former +X side points down.
    assert _area(side[0]) == pytest.approx(10 * 10)


def test_part_without_mark_is_unchanged(doc, tmp_path):
    _mark(doc, "Mark", (20, 10, 11), (0, 0, 0))
    _box(doc, "Plain", (5, 5, 5), (0, 50, 0))
    doc.recompute()
    marked, plain = _export(doc, tmp_path, ["Tee", "Plain"])
    assert marked[0] and plain[0] == []
    assert plain[1].CountFacets == 12


def test_mark_without_downward_face_logs_a_warning(doc, tmp_path, caplog):
    _mark(doc, "Lost", (5, 5, 5), (0, 80, 0))
    with caplog.at_level("WARNING"):
        [(facets, mesh)] = _export(doc, tmp_path)
    assert facets == []
    assert mesh.isSolid()
    assert "'Lost'" in caplog.text and "'Tee'" in caplog.text


def test_mark_and_part_in_different_containers(doc, tmp_path):
    """The position of the container of the helper counts. A PropertyLink would pull the body into the container."""
    import FreeCAD

    mark = _mark(doc, "Mark", (20, 10, 11), (0, 0, 0), link="App::PropertyLinkGlobal")
    group = doc.addObject("App::Part", "Helpers")
    group.addObject(mark)
    assert doc.Tee not in group.Group
    group.Placement.Base = FreeCAD.Vector(30, 0, 0)
    doc.recompute()
    [(facets, _)] = _export(doc, tmp_path)
    assert _area(facets) == pytest.approx(20 * 10)
    assert all(centre.x > 30 for centre, _, _ in facets)


def test_failed_split_still_marks_and_warns(doc, tmp_path, caplog):
    """If FreeCAD cannot split the shape, the export keeps the mesh of the part and marks whole triangles."""
    _mark(doc, "Mark", (20, 10, 11), (0, 0, 0))
    with patch("support_marks.split_faces", side_effect=RuntimeError("no luck")), caplog.at_level("WARNING"):
        [(facets, mesh)] = _export(doc, tmp_path)
    assert _area(facets) == pytest.approx(200)
    assert mesh.isSolid()
    assert "no luck" in caplog.text


def test_marks_of_a_body_from_another_document(doc, tmp_path):
    import FreeCAD

    _mark(doc, "Mark", (20, 10, 11), (0, 0, 0))
    source = tmp_path / "other.FCStd"
    doc.saveCopy(str(source))
    target = FreeCAD.newDocument("Target")
    try:
        item = {"name": "T", "source": "x.FCStd", "documents": [{"source": str(source), "bodies": ["Tee"]}]}
        specs, problems, added = fc_export.add_document_bodies(target, item, [])
        assert problems == []
        [(facets, _)] = _export(target, tmp_path, specs)
        assert _area(facets) == pytest.approx(200)
        for name in added:
            target.removeObject(name)
        assert target.Objects == []
    finally:
        FreeCAD.closeDocument(target.Name)
