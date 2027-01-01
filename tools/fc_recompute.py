"""
fc_recompute.py - Recompute a merged document. Runs inside freecadcmd, started by freecad_merge.py.

freecadcmd parses its arguments itself, so the job comes as JSON in FREECAD_TOOLS_RECOMPUTE.
"""

import json
import os
import sys
from pathlib import Path


def _title(obj):
    return f"{obj.Label} ({obj.Name})" if obj.Label != obj.Name else obj.Name


def _shape(obj):
    """The shape of an object, or None if it has no faces and no edges."""
    shape = getattr(obj, "Shape", None)
    return None if shape is None or shape.isNull() or not (shape.Faces or shape.Edges) else shape


def run(job, app):
    doc = app.openDocument(job["source"])
    objects = list(doc.Objects)
    invalid = {o.Name for o in objects if not o.isValid()}
    before = {o.Name: _shape(o) for o in objects}
    for name in job["touched"]:
        obj = doc.getObject(name)
        if obj is not None:
            obj.touch()
    doc.recompute()
    failed = []
    for obj in objects:
        if not obj.isValid():
            if obj.Name not in invalid or obj.Name in job["touched"]:
                failed.append(f"{_title(obj)}: {obj.getStatusString()}")
        elif before[obj.Name] is not None:
            shape = _shape(obj)
            if shape is None:
                failed.append(f"{_title(obj)}: has no shape")
            elif not shape.isValid() and before[obj.Name].isValid():  # a fillet that is too large: FreeCAD says nothing
                failed.append(f"{_title(obj)}: has a broken shape")
    doc.saveAs(job["target"])
    Path(job["result"]).write_text(json.dumps({"failed": failed}), encoding="utf-8")


if os.environ.get("FREECAD_TOOLS_RECOMPUTE"):
    import FreeCAD  # pylint: disable=import-error

    try:
        run(json.loads(os.environ["FREECAD_TOOLS_RECOMPUTE"]), FreeCAD)
    except Exception as error:  # freecadcmd would open a prompt
        sys.stderr.write(f"{error}\n")
        sys.stderr.flush()
        os._exit(1)
    sys.stdout.flush()
    os._exit(0)
