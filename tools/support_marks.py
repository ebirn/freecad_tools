#!/usr/bin/env python3
"""
support_marks.py - find the faces of a body that need print supports. Runs in FreeCAD.

A support mark is a helper body with the property SupportFor (App::PropertyLink) that links to a body. The export does
not print it. Each face of the body that lies in the helper and points down on the print bed gets supports.
"""

import logging
import math

logger = logging.getLogger(__name__)

PROPERTY = "SupportFor"
# Steeper faces print without supports. The small value lets a face of exactly 45 degrees count.
MIN_DOWNWARD = math.cos(math.radians(45)) - 1e-4
TOLERANCE = 0.01  # mm


def find_marks(doc, obj):
    """Return the helper bodies in doc whose SupportFor links to obj."""
    return [mark for mark in doc.Objects if getattr(mark, PROPERTY, None) == obj]


def container_placement(obj):
    """Placement of the App::Part or body that holds obj. The Shape of obj does not contain it."""
    return obj.getGlobalPlacement().multiply(obj.Placement.inverse())


def mark_shape(mark, obj):
    """Shape of the helper in the coordinates of obj.Shape."""
    shape = mark.Shape.copy()
    move = container_placement(obj).inverse().multiply(container_placement(mark))
    shape.Placement = move.multiply(shape.Placement)
    return shape


def split_faces(shape, marks):
    """Return the faces of shape as one compound, split where the border of a mark crosses them."""
    import Part  # pylint: disable=import-error

    pieces = []
    for solid in shape.generalFuse(marks)[0].Solids:
        # A piece is a part of the body or of a mark, never both, because all borders are split.
        if shape.common(solid).Volume > 0.5 * solid.Volume:
            pieces.append(solid)
    if not math.isclose(sum(piece.Volume for piece in pieces), shape.Volume, rel_tol=1e-5):
        raise ValueError("the split pieces do not have the volume of the body")
    faces = {}
    for piece in pieces:
        for face in piece.Faces:
            faces.setdefault(face.hashCode(), []).append(face)
    # Two pieces share the wall that the mark cuts into the body. It is not a face of the body.
    outside = [face for group in faces.values() for face in group if sum(other.isSame(face) for other in group) == 1]
    return Part.makeCompound(outside)


def marked_mesh(obj, marks, tolerance, rotation):
    """
    Mesh the body and find the triangles that need supports.

    Args:
        obj: FreeCAD body
        marks: helper bodies of obj, see find_marks()
        tolerance: tessellation tolerance in mm
        rotation: FreeCAD.Rotation of the body on the print plate

    Returns:
        (mesh, indices of the marked facets)
    """
    import FreeCAD  # pylint: disable=import-error
    import Mesh  # pylint: disable=import-error

    usable = []
    for mark in marks:
        if mark.Shape.isNull() or not mark.Shape.Solids:
            logger.warning(f"Support mark '{mark.Label}' for '{obj.Label}' is not a solid, so it marks nothing")
        else:
            usable.append((mark, mark_shape(mark, obj)))

    mesh = Mesh.Mesh(obj.Shape.tessellate(tolerance))
    if not usable:
        return mesh, []
    try:
        split = Mesh.Mesh(split_faces(obj.Shape, [shape for _, shape in usable]).tessellate(tolerance))
        if mesh.isSolid() and not split.isSolid():
            raise ValueError("the split mesh is not closed")
        mesh = split
    except Exception as e:  # FreeCAD raises its own error types
        logger.warning(
            f"Cannot split the faces of '{obj.Label}' at the border of its support marks ({e}). "
            "The marked area can be larger or smaller than the marks."
        )

    down = rotation.inverted().multVec(FreeCAD.Vector(0, 0, -1))
    bed = max(point.Vector.dot(down) for point in mesh.Points)
    marked, used = [], set()
    for index, facet in enumerate(mesh.Facets):
        if facet.Normal.dot(down) < MIN_DOWNWARD:
            continue
        corners = [FreeCAD.Vector(*point) for point in facet.Points]
        centre = (corners[0] + corners[1] + corners[2]) * (1 / 3)
        if centre.dot(down) > bed - TOLERANCE:
            continue  # lies on the bed
        inside = [mark.Name for mark, shape in usable if shape.isInside(centre, TOLERANCE, True)]
        if inside:
            marked.append(index)
            used.update(inside)
    for mark, _ in usable:
        if mark.Name not in used:
            logger.warning(
                f"Support mark '{mark.Label}' contains no downward face of '{obj.Label}', so it marks nothing. "
                "Check its position."
            )
    return mesh, marked
