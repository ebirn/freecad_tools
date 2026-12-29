#!/usr/bin/env python3
"""Prepare the 3D view for a screenshot. Shared by the scripts that render inside the FreeCAD GUI."""


def hide_overlays(view):
    """Hide the navigation cube and the axis crosses in this view only; the FreeCAD preferences do not change."""
    view.setAxisCross(False)
    view.setCornerCrossVisible(False)
    view.getViewer().setEnabledNaviCube(False)


def _set_visible(objects, visible):
    for obj in objects:
        try:
            if getattr(obj, "ViewObject", None) is not None:
                obj.ViewObject.Visibility = visible
        except Exception:
            pass


def show_only(doc, targets):
    """Show the targets and hide all other objects. Return an error text if a target draws nothing, else None."""
    shown = []
    for obj in targets:
        shown.append(obj)
        # A PartDesign body, or a link to one, draws nothing while the Tip of the body is hidden
        if getattr(obj, "Tip", None):
            shown.append(obj.Tip)
        # An object in a hidden assembly, part or body draws nothing
        parent = obj.getParentGeoFeatureGroup()
        while parent:
            shown.append(parent)
            parent = parent.getParentGeoFeatureGroup()
    # Hide first: to hide a group also hides the objects in it
    _set_visible(doc.Objects, False)
    _set_visible(shown, True)

    # shortcut: an assembly or part as target, or a link to one, is reported here because its content is hidden;
    # show the content too when a user needs such a screenshot
    empty = [obj for obj in targets if not obj.ViewObject.getBoundingBox().isValid()]
    return "; ".join(f"body '{obj.Label}' ({obj.Name}) draws nothing in the 3D view" for obj in empty) or None
