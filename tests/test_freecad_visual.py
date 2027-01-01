#!/usr/bin/env python3
"""Tests for freecad-diff --images: shape_align.py and freecad_visual.py. A small script takes the place of FreeCAD."""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import freecad_diff as fd  # noqa: E402
import freecad_merge as fm  # noqa: E402
import freecad_visual as fv  # noqa: E402
import shape_align  # noqa: E402
from test_freecad_diff import fcstd, prop  # noqa: E402

GREEN, RED = fv.parse_colors(fv.DEFAULT_COLORS)
CENTRE = (5, 3, 1)


# --- alignment -------------------------------------------------------------


def box_features(size=(10, 6, 2), extra=()):
    """The six faces of a box, and more features [(key, weight, point)]."""
    x, y, z = size
    faces = [
        (("x", y * z), y * z, (0, y / 2, z / 2)),
        (("x", y * z), y * z, (x, y / 2, z / 2)),
        (("y", x * z), x * z, (x / 2, 0, z / 2)),
        (("y", x * z), x * z, (x / 2, y, z / 2)),
        (("z", x * y), x * y, (x / 2, y / 2, 0)),
        (("z", x * y), x * y, (x / 2, y / 2, z)),
    ]
    return faces + list(extra)


# Marks that make the box different in each direction
MARKS = [(("hole", 1), 3.0, (2, 1, 2)), (("slot", 1), 4.0, (8, 5, 0)), (("pin", 1), 2.0, (1, 6, 1.5))]


def turned(features, axis=(0, 0, 1), angle=0, move=(0, 0, 0), mirror=False):
    axis = np.array(axis, float) / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    angle = math.radians(angle)
    rotation = np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k
    flip = np.diag([-1, 1, 1]) if mirror else np.eye(3)
    return [(key, weight, tuple(rotation @ flip @ np.array(p, float) + move)) for key, weight, p in features]


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"move": (20, 0, 0)}, "moved 20 mm"),
        ({"angle": 90, "move": (8, -2, 0)}, "rotated 90° about Z"),
        ({"axis": (1, 0, 0), "angle": 180, "move": (0, 6, 2)}, "rotated 180° about X"),
        ({"axis": (1, 2, 3), "angle": 37}, "rotated 37°"),
    ],
)
def test_motion_of_a_body(change, text):
    old = box_features(extra=MARKS)
    new = turned(old, **change)
    motion = shape_align.align(old, new, CENTRE)
    assert text in shape_align.describe(motion, CENTRE)
    assert shape_align.same(old, new, motion)


def test_moved_and_changed_body():
    old = box_features(extra=MARKS)
    new = turned(box_features(extra=[*MARKS, (("bore", 9), 9.0, (5, 3, 2))]), angle=90, move=(30, 0, 0))
    motion = shape_align.align(old, new, CENTRE)
    assert "rotated 90° about Z" in shape_align.describe(motion, CENTRE)
    assert not shape_align.same(old, new, motion)


def test_changed_body_stays_in_place():
    old = box_features(extra=MARKS)
    moved_hole = [(("hole", 1), 3.0, (4, 1, 2)), *MARKS[1:]]
    assert shape_align.align(old, box_features(extra=moved_hole), CENTRE) is None
    assert shape_align.align(old, old, CENTRE) is None
    assert shape_align.align(old, box_features((11, 7, 3)), CENTRE) is None  # nothing in common


def test_symmetric_body_takes_the_smallest_motion():
    old = box_features()
    motion = shape_align.align(old, turned(old, move=(3, 0, 0)), CENTRE)
    assert shape_align.describe(motion, CENTRE) == "moved 3 mm"


def test_mirrored_body_is_not_the_same():
    old = box_features(extra=MARKS)
    new = turned(old, mirror=True)
    assert not shape_align.same(old, new, shape_align.align(old, new, CENTRE))


@pytest.mark.parametrize("direction", [(1, 0, 0), (0, 0, -1), (1, 1, 0)])
def test_round_body(direction):
    # all centres are on one line
    def rod(along):
        along = np.array(along, float) / np.linalg.norm(along)
        return [(("disc", 1), 1.0, along * 0), (("disc", 2), 2.0, along * 20), (("side", 3), 9.0, along * 8)]

    motion = shape_align.align(rod((0, 0, 1)), rod(direction), (0, 0, 10))
    assert shape_align.same(rod((0, 0, 1)), rod(direction), motion)


# --- bodies of a document --------------------------------------------------


def shape(name):
    return prop("Shape", "Part::PropertyPartShape", f'<Part file="{name}.brp"/>')


def link(name, target):
    return prop(name, "App::PropertyLink", f'<Link value="{target}"/>')


def document(objects, **content):
    files = {f"{name}.brp": (content.get(name) or name).encode() for name in objects}
    return fcstd({name: (kind, [shape(name), *extra]) for name, (kind, *extra) in objects.items()}, files=files)


def test_only_finished_parts_are_compared():
    data = document(
        {
            "Box": ("Part::Box",),
            "Drill": ("Part::Cylinder",),
            "Part": ("Part::Cut", link("Base", "Box"), link("Tool", "Drill")),
            "Pad": ("PartDesign::Pad",),
            "Body": ("PartDesign::Body", link("Tip", "Pad")),
            "Kit": ("Part::Compound", link("Links", "Part")),
            "Copy": ("App::Link", link("LinkedObject", "Body")),
            "Sketch": ("Sketcher::SketchObject",),
        }
    )
    assert fv.bodies(fm.Document(data)) == {"Part": ("Part", "Part.brp"), "Body": ("Body", "Body.brp")}


# --- FreeCAD ---------------------------------------------------------------

BOX = np.array(
    [[x, y, z] for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
    np.float32,
)
TRIANGLES = np.array(
    [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6]]
    + [[3, 0, 4], [3, 4, 7]],
    np.uint32,
)


def cuboid(size, at=(0, 0, 0)):
    return BOX * np.array(size, np.float32) + np.array(at, np.float32)


def arrays(old, new):
    result = {}
    for side, points in (("old", old), ("new", new)):
        surface = fv._flat(points, TRIANGLES)
        ends = surface[:, :, :3]
        result |= {
            f"{side}_points": points,
            f"{side}_triangles": TRIANGLES,
            f"{side}_surface": surface,
            f"{side}_lines": np.concatenate([ends[:, [0, 1]], ends[:, [1, 2]]]),
        }
    return result


@pytest.fixture
def fake_freecad(tmp_path):
    """Takes the place of freecadcmd. The old shape file says what happens: ok, crash, hang, broken or moved."""
    np.savez(tmp_path / "shapes.npz", **arrays(cuboid((10, 10, 10)), cuboid((10, 10, 12))))
    script = tmp_path / "freecadcmd"
    script.write_text(f"""#!{sys.executable}
import json, os, shutil, sys, time
from pathlib import Path
job = json.loads(os.environ["FREECAD_TOOLS_SHAPE_DIFF"])
folder, here = Path(job["folder"]), Path(__file__).parent
with (here / "runs").open("a") as log:
    log.write(json.dumps(job["items"]) + "\\n")
for item in job["items"]:
    name = item["id"]
    (folder / (name + ".started")).touch()
    what = (folder / (name + ".old.brp")).read_text()
    if item["exact"] and what == "hang":
        time.sleep(30)
    if what == "lost" or (item["exact"] and what == "crash"):
        os._exit(3)
    shutil.copyfile(here / "shapes.npz", folder / (name + ".npz"))
    result = {{"moved": {{"kind": "same", "motion": "moved 5 mm"}}, "broken": {{"kind": "failed", "error": "no solid"}}}}
    (folder / (name + ".json")).write_text(json.dumps(result.get(what, {{"kind": "changed", "motion": ""}})))
""")
    script.chmod(0o755)
    return script


def compare(tmp_path, script, **old):
    kinds = dict.fromkeys(old, ("PartDesign::Body",))
    before, after = document(kinds, **old), document(kinds, **{name: f"{name} new" for name in old})
    picture = fv.compare(before, after, tmp_path / "out" / "Quad.png", (GREEN, RED), str(script))
    runs = tmp_path / "runs"
    return picture, [json.loads(line) for line in runs.read_text().splitlines()] if runs.exists() else []


def test_picture_of_a_changed_body(tmp_path, fake_freecad):
    picture, runs = compare(tmp_path, fake_freecad, A="ok", B="ok")
    assert len(runs) == 1 and not picture.notes
    with Image.open(picture.path) as image:
        assert image.size == (3 * fv.PANEL[0], 2 * (fv.PANEL[1] + 2 * fv.CAPTION))


def test_crash_and_hang_repeat_only_that_body_without_the_cut(tmp_path, fake_freecad, monkeypatch):
    monkeypatch.setattr(fv.compare_shapes, "__defaults__", (1.5,))
    picture, runs = compare(tmp_path, fake_freecad, A="ok", B="crash", C="hang", D="lost")
    assert [[(i["id"], i["exact"]) for i in run] for run in runs] == [
        [("0", True), ("1", True), ("2", True), ("3", True)],
        [("1", False), ("2", True), ("3", True)],
        [("2", False), ("3", True)],
        [("3", False)],
    ]
    assert picture.path and picture.notes == ["D: no picture, FreeCAD crashed"]


def test_bodies_without_a_picture_get_a_note(tmp_path, fake_freecad):
    picture, _ = compare(tmp_path, fake_freecad, A="moved", B="broken")
    assert picture.path is None and not (tmp_path / "out").exists()
    assert picture.notes == ["A: same shape, moved 5 mm", "B: no picture, no solid"]


def test_same_shape_data_needs_no_freecad(tmp_path):
    kinds = {"A": ("PartDesign::Body",)}
    data = document(kinds)
    assert fv.compare(data, data, tmp_path / "x.png", (GREEN, RED), "/does/not/exist") == fv.Picture()


def test_freecad_that_does_not_start(tmp_path, fake_freecad):
    fake_freecad.write_text(f"#!{sys.executable}\nprint('no license')\n")
    with pytest.raises(fd.FcstdError, match="no license"):
        compare(tmp_path, fake_freecad, A="ok")


def test_long_picture_is_cut(tmp_path, fake_freecad, monkeypatch):
    monkeypatch.setattr(fv, "MAX_BODIES", 1)
    picture, _ = compare(tmp_path, fake_freecad, A="ok", B="ok")
    assert picture.notes == ["B: 200 mm³ added (not in the picture)"]


# --- meshes and drawing ----------------------------------------------------


def test_mesh_difference():
    added, removed, volumes = fv.mesh_difference(arrays(cuboid((10, 10, 10)), cuboid((10, 5, 12))))
    assert volumes == pytest.approx([100, 500], rel=1e-4)
    assert added[:, :, 2].min() == pytest.approx(10) and removed[:, :, 1].min() == pytest.approx(5)


def test_mesh_difference_without_the_skin_of_facets():
    _, _, volumes = fv.mesh_difference(arrays(cuboid((10, 10, 10)), cuboid((10, 10, 10.0001))))
    assert volumes == [0, 0]


def test_open_mesh_is_an_error():
    data = arrays(cuboid((1, 1, 1)), cuboid((1, 1, 1)))
    data["old_triangles"] = TRIANGLES[:-1]
    with pytest.raises(ValueError, match="not closed"):
        fv.mesh_difference(data)


def test_drawing():
    base, top = (fv._flat(cuboid((10, 10, 5), at), TRIANGLES) for at in ((0, 0, 0), (0, 0, 5)))
    camera = fv.Camera([base, top])
    solid = np.asarray(fv.draw(camera, [(base, (200, 200, 200)), (top, GREEN)])).astype(int)
    height, width = fv.PANEL[1], fv.PANEL[0]
    assert (solid[2, 2] == 255).all()  # background
    upper, lower = solid[height // 2 - 60, width // 2], solid[height - 120, width // 2 + 30]
    assert upper[1] > 2 * upper[0]
    assert lower[0] == lower[1] == lower[2]
    seen_through = np.asarray(fv.draw(camera, [(top, RED)], clear=base)).astype(int)
    assert seen_through[height - 120, width // 2 + 30].min() > 150  # light grey
    # A nearer body hides the other one
    behind = fv._flat(cuboid((2, 2, 2), (4, 4, 1)), TRIANGLES)
    hidden = np.asarray(fv.draw(camera, [(behind, RED), (base, (200, 200, 200)), (top, GREEN)])).astype(int)
    assert not ((hidden[..., 0] > 150) & (hidden[..., 1] < 80)).any()


@pytest.mark.parametrize("text", ["blue, orange", "#0000ff,#ffa500"])
def test_colors(text):
    assert fv.parse_colors(text) == ((0, 0, 255), (255, 165, 0))


@pytest.mark.parametrize("text", ["blue", "blue,orange,red", "blue,notacolour"])
def test_wrong_colors(text):
    with pytest.raises(fd.FcstdError, match="--colors"):
        fv.parse_colors(text)


# --- command line ----------------------------------------------------------


@pytest.fixture
def two_files(tmp_path, monkeypatch, fake_freecad):
    monkeypatch.setenv("FREECAD_CMD", str(fake_freecad))
    monkeypatch.chdir(tmp_path)
    kinds = {"A": ("PartDesign::Body",), "B@b": ("PartDesign::Body",)}
    (tmp_path / "Old.FCStd").write_bytes(document(kinds, **{"A": "ok", "B@b": "moved"}))
    (tmp_path / "My New.FCStd").write_bytes(document(kinds, **{"A": "x", "B@b": "y"}))
    return ["Old.FCStd", "My New.FCStd"]


def test_command(two_files, capfdbinary):
    assert fd.main([*two_files, "--images", "pictures"]) == 0
    out = capfdbinary.readouterr().out.decode()
    assert "Picture: pictures/My_New.png\nB@b: same shape, moved 5 mm\n" in out
    with Image.open("pictures/My_New.png") as image:
        assert GREEN in image.getcolors(1 << 24)[0] or any(color == GREEN for _, color in image.getcolors(1 << 24))


def test_command_with_colors_and_address(two_files, capfdbinary):
    options = ["--images", "pictures", "--colors", "blue,orange", "--markdown", "--image-url", "https://example.org/x/"]
    assert fd.main([*two_files, *options]) == 0
    out = capfdbinary.readouterr().out.decode()
    assert "](https://example.org/x/My_New.png)" in out
    assert "- B&#64;b: same shape, moved 5 mm" in out  # no mention of a GitHub user
    with Image.open("pictures/My_New.png") as image:
        assert any(color == (0, 0, 255) for _, color in image.getcolors(1 << 24))


def test_text_stays_if_the_picture_fails(two_files, fake_freecad, capfdbinary):
    fake_freecad.write_text("#!/bin/sh\necho broken\n")
    assert fd.main([*two_files, "--images", "pictures"]) == 0
    assert b"No picture: FreeCAD did not compare the shapes: broken" in capfdbinary.readouterr().out


def test_wrong_calls(two_files, monkeypatch, caplog):
    assert fd.main([two_files[0], "--images", "x"]) == 2
    assert fd.main([*two_files, "--colors", "blue,orange"]) == 2
    assert fd.main([*two_files, "--images", "x", "--colors", "blue"]) == 1
    monkeypatch.setattr(fv.binary_discovery, "find_freecadcmd", lambda: None)
    assert fd.main([*two_files, "--images", "x"]) == 1
    assert "needs FreeCAD" in caplog.text
