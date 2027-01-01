"""
fc_shape_diff.py - Compare the shapes of bodies. Runs inside freecadcmd, started by freecad_visual.py.

The job comes as JSON in FREECAD_TOOLS_SHAPE_DIFF: {"folder", "items": [{"id", "exact"}]}. The folder has the files
<id>.old.brp and <id>.new.brp (or .bin). For each item this script writes <id>.npz and then <id>.json. FreeCAD can crash
in a cut, so it writes each result at once, and <id>.started first.

It reads only shape files and opens no document, so no Python code from a document can run.
"""

import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shape_align  # noqa: E402  # pylint: disable=import-error

MIN_EDGE = 0.5  # mm, shorter edges are no good features


def read_shape(folder, name):
    import Part  # pylint: disable=import-error

    shape = Part.Shape()
    text, binary = folder / f"{name}.brp", folder / f"{name}.bin"
    if text.exists():
        shape.importBrep(str(text))
    elif binary.exists():
        shape.importBinary(str(binary))
    return shape if not shape.isNull() and shape.Solids else None


def features(shape):
    found = [
        (("face", type(f.Surface).__name__, round(f.Area, 2), len(f.Edges)), f.Area, tuple(f.CenterOfMass))
        for f in shape.Faces
    ]
    found += [
        (("edge", round(e.Length, 2)), 0.1 * e.Length, tuple(e.CenterOfMass))
        for e in shape.Edges
        if e.Length > MIN_EDGE
    ]
    return found


def tolerance(shape):
    return max(0.01, min(0.1, shape.BoundBox.DiagonalLength * 2e-4))


def surface(shape, size):
    """Triangles with their normals, as array [n, 3 corners, position and normal]. Each face is smooth in itself."""
    parts = [np.zeros((0, 3, 6))]
    for face in shape.Faces:
        points, triangles = face.tessellate(size)
        if not triangles:
            continue
        corners = np.array([tuple(p) for p in points], float)[np.array(triangles)]
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        at_point = np.zeros((len(points), 3))
        for corner in range(3):
            np.add.at(at_point, np.array(triangles)[:, corner], normal)
        at_point /= np.maximum(np.linalg.norm(at_point, axis=1, keepdims=True), 1e-12)
        parts.append(np.concatenate([corners, at_point[np.array(triangles)]], axis=2))
    return np.concatenate(parts).astype(np.float32)


def lines(shape, size):
    """The edges as line segments, array [n, 2, 3]."""
    parts = [np.zeros((0, 2, 3))]
    for edge in shape.Edges:
        try:
            points = np.array([tuple(p) for p in edge.discretize(Deflection=size * 2)], float)
        except Exception:  # a point without length, such as the tip of a cone
            continue
        if len(points) > 1:
            parts.append(np.stack([points[:-1], points[1:]], axis=1))
    return np.concatenate(parts).astype(np.float32)


def _moved(shape, motion):
    import FreeCAD  # pylint: disable=import-error

    rotation, translation = motion
    values = [float(v) for i in range(3) for v in (*rotation[i], translation[i])]
    result = shape.copy()
    result.transformShape(FreeCAD.Matrix(*values, 0, 0, 0, 1))
    return result


def compare(folder, item):
    """Write the surfaces of one body. Return the text part of the result."""
    name = item["id"]
    old, new = (read_shape(folder, f"{name}.{side}") for side in ("old", "new"))
    if old is None and new is None:
        return {"kind": "empty"}
    result, arrays = {"kind": "changed", "motion": ""}, {}
    if old is None or new is None:
        result["kind"] = "added" if old is None else "removed"
    else:
        centre = tuple(old.BoundBox.Center)
        old_features, new_features = features(old), features(new)
        motion = shape_align.align(old_features, new_features, centre)
        if motion:
            result["motion"] = shape_align.describe(motion, centre)
        if abs(old.Volume - new.Volume) < 1e-3 and shape_align.same(old_features, new_features, motion):
            return result | {"kind": "same"}
        if motion:
            old = _moved(old, motion)
    size = tolerance(new or old)
    if old is not None and new is not None:
        result["volumes"] = [old.Volume, new.Volume]
        if item["exact"]:
            added, removed = new.cut(old), old.cut(new)
            error = abs(added.Volume - removed.Volume - (new.Volume - old.Volume))
            # A cut can give a wrong result without an error message, but then the volumes do not fit
            if error < max(0.05, 1e-5 * new.Volume):
                result["exact"] = [added.Volume, removed.Volume]
                arrays.update(added=surface(added, size), removed=surface(removed, size))
        if "exact" not in result:
            for side, shape in (("old", old), ("new", new)):
                points, triangles = shape.tessellate(size)
                arrays[f"{side}_points"] = np.array([tuple(p) for p in points], np.float32)
                arrays[f"{side}_triangles"] = np.array(triangles, np.uint32)
    for side, shape in (("old", old), ("new", new)):
        if shape is not None:
            arrays[f"{side}_surface"], arrays[f"{side}_lines"] = surface(shape, size), lines(shape, size)
    np.savez(folder / f"{name}.npz", **arrays)
    return result


def run(job):
    folder = Path(job["folder"])
    for item in job["items"]:
        (folder / f"{item['id']}.started").touch()
        try:
            result = compare(folder, item)
        except Exception as error:  # one bad shape must not stop the others
            result = {"kind": "failed", "error": str(error) or type(error).__name__}
        part = folder / f"{item['id']}.part"
        part.write_text(json.dumps(result), encoding="utf-8")
        part.replace(folder / f"{item['id']}.json")


if os.environ.get("FREECAD_TOOLS_SHAPE_DIFF"):
    try:
        run(json.loads(os.environ["FREECAD_TOOLS_SHAPE_DIFF"]))
    except Exception as error:  # freecadcmd would open a prompt
        sys.stderr.write(f"{error}\n")
        sys.stderr.flush()
        os._exit(1)
    os._exit(0)
