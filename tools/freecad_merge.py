"""
freecad_merge.py - Three-way merge of FreeCAD documents (freecad-merge, also as a git merge driver).

The merge works on objects and their properties, not on lines. If one side changed a property, the result has that
change. If both sides changed it in different ways, that is a conflict: the result keeps "ours" and the merge fails.

Computed data (shapes, positions of attached objects) cannot be merged. FreeCAD must calculate it again, so the merge
marks the changed objects and, if FreeCAD is installed, recomputes the document (fc_recompute.py). Without that step, or
if an object fails in it, the merge does not report success.

The result starts as "ours". Changes of "theirs" are copied into it, together with the files they refer to.
"""

import argparse
import copy
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

# Import the sibling modules from this file's own folder, never another installed `tools` package.
if __package__:
    from . import binary_discovery
    from . import freecad_diff as fd
else:  # run as a script: tools/ is sys.path[0]
    import binary_discovery  # pylint: disable=import-error
    import freecad_diff as fd  # pylint: disable=import-error

logger = logging.getLogger(__name__)

RECOMPUTE_SCRIPT = Path(__file__).resolve().parent / "fc_recompute.py"
RECOMPUTE_TIMEOUT = 900  # seconds

# A sketch is one unit: its constraints refer to its geometry by number.
SKETCH = ("Constraints", "Geometry", "ExternalGeo", "ExternalGeometry", "ExternalTypes", "FullyConstrained")
VIEW_PROPERTY = "Visibility"  # stored with the model, but only a view setting
IGNORED = (fd.SKIP_PROPERTIES - {"Label"}) | {VIEW_PROPERTY}
AUTOMATIC_NAME = re.compile(r".*\D\d{3,}")  # Sketch012: FreeCAD numbers the second object of a name
LINK_LIST = "App::PropertyLinkList"


class MergeError(Exception):
    """The merge cannot run at all."""


@dataclass
class Unit:
    """Properties that change together. `value` is what the user edits, `derived` is what FreeCAD calculates."""

    names: tuple
    paths: tuple = ()  # expressions
    value: str = ""
    derived: str = ""
    settled: bool = True  # False: a change of `derived` can also be an edit, such as a moved line in a free sketch


@dataclass
class Report:
    changes: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    touched: set = field(default_factory=set)


# --- reading ---------------------------------------------------------------


class Obj:
    def __init__(self, element, declaration):
        self.element = element
        self.declaration = declaration
        self.type_id = declaration.get("type", "?") if declaration is not None else "?"

    @property
    def container(self):
        found = self.element.find("Properties")
        return found if found is not None else ET.SubElement(self.element, "Properties", {"Count": "0"})

    def properties(self):
        return {p.get("name"): p for p in self.container if p.tag == "Property"}

    def expressions(self):
        engine = self.properties().get("ExpressionEngine")
        found = engine.iter("Expression") if engine is not None else ()
        return {(e.get("path") or "").lstrip("."): e for e in found}

    def label(self):
        prop = self.properties().get("Label")
        return prop[0].get("value") if prop is not None and len(prop) else None


class Document:
    """One side of the merge. `files` maps an XML element to the archive part that its `file` attribute names."""

    def __init__(self, data):
        self.archive = fd._Archive(data)
        self.zip = zipfile.ZipFile(self.archive._zip.fp)
        self.root = self.archive.root
        names = set(self.zip.namelist())
        self.gui = None
        if "GuiDocument.xml" in names:
            xml = self.zip.read("GuiDocument.xml")
            if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
                raise fd.FcstdError("GuiDocument.xml declares a DTD")
            self.gui = ET.fromstring(xml)
        self.files = {}
        for root in (self.root, self.gui) if self.gui is not None else (self.root,):
            for element in root.iter():
                if element.get("file") in names:
                    self.files[element] = (self.zip, element.get("file"))
        for tag in ("Objects", "ObjectData"):
            if self.root.find(tag) is None:
                raise fd.FcstdError(f"Document.xml has no {tag}")

    @property
    def declarations(self):
        return self.root.find("Objects")

    @property
    def data(self):
        return self.root.find("ObjectData")

    def objects(self):
        declared = {o.get("name"): o for o in self.declarations if o.tag == "Object"}
        return {o.get("name"): Obj(o, declared.get(o.get("name"))) for o in self.data if o.tag == "Object"}

    def views(self):
        found = self.gui.find("ViewProviderData") if self.gui is not None else None
        return {v.get("name"): v for v in found} if found is not None else {}

    def dependencies(self):
        return {d.get("Name"): d for d in self.declarations if d.tag == "ObjectDeps"}

    def adopt(self, element, other):
        """A copy of an element of another document, with the archive parts that it refers to."""
        result = copy.deepcopy(element)
        for old, new in zip(element.iter(), result.iter(), strict=True):
            if old in other.files:
                self.files[new] = other.files[old]
        return result

    def version(self):
        found = re.match(r"\d+\.\d+", self.root.get("ProgramVersion") or "")
        return found.group() if found else "?"


def link_names(element):
    """Names of the objects in the same document that an element links to."""
    names = set()
    for item in element.iter():
        if item.tag in ("Link", "LinkSub"):
            names.add(item.get("value") or item.get("obj") or "")
        elif item.tag == "XLink" and not item.get("file"):
            names.add(item.get("name") or "")
    return names - {""}


# --- units -----------------------------------------------------------------


def _integer(prop):
    found = next(prop.iter("Integer"), None) if prop is not None else None
    return int(found.get("value", "0")) if found is not None else 0


def _sketch_unit(names, props, expressions):
    paths = tuple(sorted(p for p in expressions if p.split(".")[0].split("[")[0] == "Constraints"))
    value, derived = [], []
    if "Constraints" in props:
        for index, element in enumerate(props["Constraints"].iter("Constrain")):
            keys = (f"Constraints[{index}]", f"Constraints.{element.get('Name')}")
            driven = [fd._expression(expressions[k].get("expression") or "") for k in keys if k in expressions]
            line = fd._constraint_line(element)
            if driven or element.get("IsDriving") == "0":  # the value is a result
                derived.append(line)
                element = copy.deepcopy(element)  # copy.copy() shares the attributes
                element.set("Value", "0")
                line = fd._constraint_line(element)
            value.append(" := ".join([line, *driven]))
    if "Geometry" in props:
        for index, element in enumerate(props["Geometry"].iter("Geometry")):
            line = fd._geometry_line(index, element)
            derived.append(line)
            value.append(
                f"geometry {index}: {element.get('type')}{' (construction)' * line.endswith('(construction)')}"
            )
    if "ExternalGeometry" in props:
        value += [f"external {fd._element_text(e, None)}" for e in props["ExternalGeometry"].iter("Link")]
    full = props.get("FullyConstrained")
    settled = full is not None and len(full) > 0 and full[0].get("value") == "true"
    return Unit(names, paths, "\n".join(value), "\n".join(derived), settled)


def _masked_placement(prop, paths):
    """A placement without the parts that expressions calculate."""
    element = copy.deepcopy(next(prop.iter("PropertyPlacement")))
    for path in paths:
        axis = re.fullmatch(r"\w+\.Base\.([xyz])", path)
        for key in [f"P{axis.group(1)}"] if axis else ("Q0", "Q1", "Q2", "Q3"):
            element.set(key, "0")
    return fd._placement(element)


def _cells(prop):
    return {c.get("address"): c for c in prop.iter("Cell")} if prop is not None else {}


def _cell_text(cell):
    if cell is None:
        return None
    skip = {"address", "content"}
    return " ".join(
        [fd._expression(cell.get("content") or "")] + [f"{k}={v}" for k, v in cell.items() if k not in skip]
    )


def units(obj, document, assembly_members=frozenset()):
    """{key: Unit} of one object."""
    props, expressions = obj.properties(), obj.expressions()
    result = {}
    placement_is_derived = (
        _integer(props.get("MapMode")) != 0
        or (obj.type_id.startswith("PartDesign::") and "BaseFeature" in props and obj.type_id != "PartDesign::Body")
        or obj.element.get("name") in assembly_members
    )
    sketch = tuple(n for n in SKETCH if n in props) if obj.type_id.startswith("Sketcher::") else ()
    used = set()
    if sketch:
        unit = _sketch_unit(sketch, props, expressions)
        result["sketch"] = unit
        used.update(unit.paths)
    for name, prop in props.items():
        if name in IGNORED or name in sketch or name.startswith(("_", "Cache_")):
            continue
        kind = prop.get("type", "")
        if "Shape" in kind and not (name == "Shape" and obj.type_id == "Part::Feature"):
            continue
        paths = tuple(sorted(p for p in expressions if re.split(r"[.\[]", p)[0] == name))
        used.update(paths)
        driven = "\n".join(f"{p} := {fd._expression(expressions[p].get('expression') or '')}" for p in paths)
        try:
            text = "\n".join(fd._property_lines(prop, obj.type_id, document.archive, {}))
            if name in paths:
                text, derived = "", text
            elif paths and kind == "App::PropertyPlacement":
                text, derived = _masked_placement(prop, paths), text
            elif name == "Placement" and placement_is_derived:
                text, derived = "", text
            elif name in ("Placement1", "Placement2") and "Reference1" in props:  # an assembly joint
                text, derived = "", text
            else:
                derived = ""
        except (ValueError, TypeError, OverflowError, StopIteration):
            text, derived = ET.tostring(prop, encoding="unicode").strip(), ""
        names = (name,)
        if name == "Placement":
            # FreeCAD takes the position from the stored shape when it opens a file, so the calculated shape goes along
            extra = ["LinkPlacement"] + ["Shape"] * (obj.type_id != "Part::Feature")
            names += tuple(n for n in extra if n in props)
        result[name] = Unit(names, paths, "\n".join(filter(None, [driven, text])), derived)
    if obj.type_id == "Part::Feature" and "Placement" in result and "Shape" in result:
        # An imported shape contains its position, so one side cannot move it while the other side replaces it
        place, shape = result.pop("Placement"), result.pop("Shape")
        result["Placement and Shape"] = Unit(
            place.names + shape.names,
            place.paths + shape.paths,
            f"{place.value}\n{shape.value}",
            place.derived + shape.derived,
        )
    if "cells" in props and obj.type_id != "Assembly::BomObject":  # FreeCAD calculates a BOM
        for address, cell in _cells(props["cells"]).items():
            result[f"cell {address}"] = Unit((), (), _cell_text(cell))
    for path in set(expressions) - used:
        result[f"expression {path}"] = Unit((), (path,), fd._expression(expressions[path].get("expression") or ""))
    return result


def _assembly_members(document):
    members = set()
    for obj in document.objects().values():
        group = obj.properties().get("Group")
        if obj.type_id == "Assembly::AssemblyObject" and group is not None:
            members |= link_names(group)
    return frozenset(members)


def _values(found):
    return {key: unit.value for key, unit in found.items()}


# --- merging ---------------------------------------------------------------


def _short(unit):
    if unit is None:
        return "(none)"
    text = unit.value.replace("\n", "; ") or unit.derived.replace("\n", "; ") or "(empty)"
    return text if len(text) <= 120 else text[:117] + "..."


def _set_count(element, tag):
    element.set("Count", str(sum(1 for e in element if e.tag == tag)))


class Merge:
    def __init__(self, base, ours, theirs):
        self.base, self.ours, self.theirs = (Document(d) for d in (base, ours, theirs))
        self.report = Report()
        self.ours_changed, self.taken_views = set(), set()
        self.members = [_assembly_members(d) for d in (self.base, self.ours, self.theirs)]

    def run(self):
        self._rename_automatic_names()
        base, ours, theirs = (d.objects() for d in (self.base, self.ours, self.theirs))
        self.ours_changed = {
            n for n in ours if n not in base or self._object_values(0, base[n]) != self._object_values(1, ours[n])
        }
        dangling = self._dangling(self.ours) | self._dangling(self.theirs)
        self._merge_document_properties()
        for name in base:
            if name in ours and name not in theirs:
                self._delete(name, base[name], ours[name])
        for name, obj in theirs.items():
            if name not in base:
                self._add(name, obj, ours.get(name))
            elif name in ours:
                self._merge_object(name, base[name], ours[name], obj)
            elif self._object_values(0, base[name]) != self._object_values(2, obj):
                self.report.conflicts.append(f"{self._title(obj)}: deleted in ours, changed in theirs")
        self._merge_views()
        for name, target in sorted(self._dangling(self.ours) - dangling):
            self.report.conflicts.append(f"{name}: uses {target}, which the merge deleted")
        self._update_dependencies()
        versions = {d.version() for d in (self.ours, self.theirs)}
        if len(versions) > 1:
            self.report.notes.append(
                f"the two sides were saved by different FreeCAD versions: {', '.join(sorted(versions))}"
            )
        return self.report

    def _units(self, side, obj):
        return units(obj, (self.base, self.ours, self.theirs)[side], self.members[side])

    def _object_values(self, side, obj):
        return obj.type_id, _values(self._units(side, obj))

    @staticmethod
    def _title(obj):
        name, label = obj.element.get("name"), obj.label()
        return f"{label} ({name})" if label and label != name else name

    # --- objects

    def _rename_automatic_names(self):
        """Two people who add a sketch both get Sketch012. These are different objects, so theirs gets a new name."""
        base, ours, theirs = (d.objects() for d in (self.base, self.ours, self.theirs))
        taken = set(base) | set(ours) | set(theirs)
        both = [n for n in theirs if n in ours and n not in base and AUTOMATIC_NAME.fullmatch(n)]
        renames = {}
        for name in both:
            if self._object_values(1, ours[name]) == self._object_values(2, theirs[name]):
                continue
            stem, digits = re.fullmatch(r"(.*\D)(\d+)", name).groups()
            number = int(digits)
            while f"{stem}{number:03d}" in taken:
                number += 1
            renames[name] = f"{stem}{number:03d}"
            taken.add(renames[name])
        if renames:
            _rename_objects(self.theirs, renames)
            self.members[2] = _assembly_members(self.theirs)
            for old, new in renames.items():
                self.report.notes.append(f"both sides added {old}: the one of theirs is now {new}")

    def _delete(self, name, base, ours):
        if self._object_values(0, base) != self._object_values(1, ours):
            self.report.conflicts.append(f"{self._title(ours)}: changed in ours, deleted in theirs")
            return
        self.report.changes.append(f"delete {self._title(ours)}")
        self.ours.data.remove(ours.element)
        for element in list(self.ours.declarations):
            if name in (element.get("name"), element.get("Name")):
                self.ours.declarations.remove(element)
        view = self.ours.views().get(name)
        if view is not None:
            self.ours.gui.find("ViewProviderData").remove(view)

    def _add(self, name, theirs, ours):
        if ours is not None:
            if self._object_values(1, ours) != self._object_values(2, theirs):
                self.report.conflicts.append(f"{self._title(ours)}: added on both sides with different content")
            return
        self.report.changes.append(f"add {self._title(theirs)}")
        self.report.touched.add(name)
        declaration = copy.deepcopy(theirs.declaration)
        ids = {int(d.get("id", "0")) for d in self.ours.declarations if d.tag == "Object"}
        if int(declaration.get("id", "0")) in ids:
            declaration.set("id", str(max(ids) + 1))
        self.ours.declarations.append(declaration)
        self.ours.data.append(self.ours.adopt(theirs.element, self.theirs))

    def _merge_object(self, name, base, ours, theirs):
        title = self._title(ours)
        if theirs.type_id != base.type_id or ours.type_id != base.type_id:
            if not theirs.type_id == ours.type_id:
                self.report.conflicts.append(f"{title}: the object type changed")
                return
        b, o, t = self._units(0, base), self._units(1, ours), self._units(2, theirs)
        for key in sorted(set(b) | set(t)):
            ub, uo, ut = b.get(key), o.get(key), t.get(key)
            action = _decide(ub, uo, ut)
            if action == "conflict" and self._merge_list(key, base, ours, theirs):
                self.report.changes.append(f"merge {title}.{key}")
                self.report.touched.add(name)
            elif action == "conflict":
                self.report.conflicts.append(
                    f"{title}.{key}: base {_short(ub)} | ours {_short(uo)} | theirs {_short(ut)}"
                    if key != "sketch"
                    else f"{title}: both sides changed this sketch"
                )
            elif action == "take":
                self._take(key, ours, theirs, uo, ut)
                self.report.touched.add(name)
                if _value(ub) != _value(ut):
                    self.report.changes.append(f"set {title}.{key}" if key != "sketch" else f"set sketch {title}")
                    self._check_edges(title, name, ours, ut)
            elif action == "derived" and name in self.members[1] and key == "Placement":
                self.report.notes.append(f"{title}: moved on both sides, check its position in the assembly")

    def _take(self, key, ours, theirs, old, new):
        """Copy the properties and expressions of a unit from theirs."""
        if key.startswith("cell "):
            self._take_cell(key.split(" ", 1)[1], ours, theirs)
            return
        container, mine, other = ours.container, ours.properties(), theirs.properties()
        for name in dict.fromkeys((old.names if old else ()) + (new.names if new else ())):
            copied = self.ours.adopt(other[name], self.theirs) if name in other else None
            if name in mine:
                index = list(container).index(mine[name])
                container.remove(mine[name])
                if copied is not None:
                    container.insert(index, copied)
            elif copied is not None:
                container.append(copied)
        _set_count(container, "Property")
        source, target = theirs.expressions(), ours.expressions()
        paths = set(old.paths if old else ()) | set(new.paths if new else ())
        if not paths:
            return
        if "ExpressionEngine" not in ours.properties():
            container.append(copy.deepcopy(other["ExpressionEngine"]))
            _set_count(container, "Property")
            engine = container[-1].find("ExpressionEngine")
            engine[:] = []
        engine = ours.properties()["ExpressionEngine"].find("ExpressionEngine")
        for path in paths:
            if path in target:
                engine.remove(target[path])
            if path in source:
                engine.append(copy.deepcopy(source[path]))
        engine.set("count", str(len(engine.findall("Expression"))))

    def _take_cell(self, address, ours, theirs):
        holder = ours.properties()["cells"].find("Cells")
        mine, other = _cells(ours.properties()["cells"]), _cells(theirs.properties().get("cells"))
        if address in mine:
            holder.remove(mine[address])
        if address in other:
            holder.append(copy.deepcopy(other[address]))
        _set_count(holder, "Cell")

    def _merge_list(self, key, base, ours, theirs):
        """Both sides changed a list of objects, such as the content of a group: apply both changes."""
        props = [x.properties().get(key) for x in (base, ours, theirs)]
        if any(p is None or p.get("type") != LINK_LIST or len(p) != 1 for p in props):
            return False
        b, o, t = ([e.get("value") for e in p[0]] for p in props)
        if any(len(set(names)) != len(names) for names in (b, o, t)):
            return False
        common = set(b) & set(o) & set(t)
        orders = [[n for n in names if n in common] for names in (b, o, t)]
        if not orders[0] == orders[1] == orders[2]:  # the order can have a meaning, so no guess
            return False
        merged = [n for n in o if n in t or n not in b]
        for index, name in enumerate(t):
            if name not in b and name not in merged:
                before = next((n for n in reversed(t[:index]) if n in merged), None)
                merged.insert(merged.index(before) + 1 if before else 0, name)
        holder = props[1][0]
        holder[:] = [ET.Element("Link", {"value": n}) for n in merged]
        holder.set("count", str(len(merged)))
        return True

    def _check_edges(self, title, name, ours, unit):
        """Edges and faces are numbers in the shape of their side. FreeCAD can select another one after the merge."""
        props = ours.properties()
        picked = [
            props[n]
            for n in (unit.names if unit else ())
            if n in props and re.search(r'"[^"]*(?:Edge|Face|Vertex)\d', ET.tostring(props[n], encoding="unicode"))
        ]
        if picked and self._upstream(name) & self.ours_changed:
            self.report.notes.append(
                f"{title}: check the edges and faces that it uses, ours changed the model below them"
            )

    def _upstream(self, name):
        objects = self.ours.objects()
        found, open_ = set(), [name]
        while open_:
            obj = objects.get(open_.pop())
            new = link_names(obj.element) - found if obj else set()
            found |= new
            open_ += new
        return found - {name}

    # --- document, view settings, dependencies

    def _merge_document_properties(self):
        sides = []
        for document in (self.base, self.ours, self.theirs):
            found = {}
            for prop in fd._properties(document.root):
                if prop.get("name") not in fd.SKIP_DOCUMENT_PROPERTIES:
                    found[prop.get("name")] = (prop, "\n".join(fd._property_lines(prop, "", document.archive, {})))
            sides.append(found)
        base, ours, theirs = sides
        container = self.ours.root.find("Properties")
        for name in sorted(set(base) | set(theirs)):
            b, o, t = (side.get(name, (None, None))[1] for side in sides)
            if t in (b, o):
                continue
            if o != b:
                self.report.conflicts.append(f"document {name}: base {b} | ours {o} | theirs {t}")
                continue
            self.report.changes.append(f"set document {name}")
            if name in ours:
                container.remove(ours[name][0])
            if name in theirs:
                container.append(self.ours.adopt(theirs[name][0], self.theirs))
        if container is not None:
            _set_count(container, "Property")

    def _merge_views(self):
        """View settings never cause a conflict: ours wins."""
        kept, self.taken_views = set(), set()
        base, ours, theirs = (d.objects() for d in (self.base, self.ours, self.theirs))
        for name in set(base) & set(ours) & set(theirs):
            self._merge_view_properties(name, base[name], ours[name], theirs[name], {VIEW_PROPERTY}, kept)
        if self.ours.gui is not None and self.theirs.gui is not None:
            base, mine, theirs = (d.views() for d in (self.base, self.ours, self.theirs))
            container = self.ours.gui.find("ViewProviderData")
            present = self.ours.objects()
            for name, view in theirs.items():
                if name not in mine and name in present and container is not None:
                    container.append(self.ours.adopt(view, self.theirs))
                elif name in mine and name in base:
                    sides = (Obj(v[name], None) for v in (base, mine, theirs))
                    self._merge_view_properties(name, *sides, None, kept)
            if container is not None:
                container.set("Count", str(len(container)))
        if self.taken_views:
            self.report.changes.append(f"set view settings of {', '.join(sorted(self.taken_views))}")
        if kept:
            self.report.notes.append(f"view settings changed on both sides, kept ours: {', '.join(sorted(kept))}")

    def _merge_view_properties(self, title, base, ours, theirs, only, kept):
        documents = (self.base, self.ours, self.theirs)
        props = [x.properties() for x in (base, ours, theirs)]
        for name in set(props[0]) | set(props[2]):
            if only is not None and name not in only:
                continue
            b, o, t = (_view_text(p.get(name), d) for p, d in zip(props, documents, strict=True))
            if t in (b, o):
                continue
            if o != b:
                kept.add(title)
                continue
            if name in props[1]:
                ours.container.remove(props[1][name])
            if name in props[2]:
                ours.container.append(self.ours.adopt(props[2][name], self.theirs))
            _set_count(ours.container, "Property")
            self.taken_views.add(title)

    def _dangling(self, document):
        objects = document.objects()
        return {(self._title(o), target) for o in objects.values() for target in link_names(o.element) - set(objects)}

    def _update_dependencies(self):
        declarations, objects = self.ours.declarations, self.ours.objects()
        mine, other = self.ours.dependencies(), self.theirs.dependencies()
        for name in self.report.touched:
            if name not in mine and name not in other:
                continue
            names = [d.get("Name") for s in (mine, other) if name in s for d in s[name]]
            entry = ET.Element("ObjectDeps", {"Name": name})
            for target in dict.fromkeys(names):
                if target in objects:
                    ET.SubElement(entry, "Dep", {"Name": target})
            entry.set("Count", str(len(entry)))
            if name in mine:
                index = list(declarations).index(mine[name])
                declarations.remove(mine[name])
            else:
                index = sum(1 for d in declarations if d.tag == "ObjectDeps")
            declarations.insert(index, entry)
        for declaration in declarations:
            if declaration.tag == "Object" and declaration.get("name") in self.report.touched:
                declaration.set("Touched", "1")  # FreeCAD recomputes these objects, even if it opens the file later
        _set_count(declarations, "Object")
        _set_count(self.ours.data, "Object")


def _value(unit):
    return None if unit is None else unit.value


def _decide(base, ours, theirs):
    """'keep' ours, 'take' theirs, 'derived' (both differ, but FreeCAD calculates it) or 'conflict'."""

    def same(a, b):
        return _value(a) == _value(b) and (a is None or a.derived == b.derived)

    if same(base, theirs) or same(ours, theirs):
        return "keep"
    if same(base, ours):
        return "take"
    if _value(theirs) == _value(base) or _value(theirs) == _value(ours):  # theirs differs in calculated data only
        return "derived" if theirs is None or theirs.settled else "conflict"
    if _value(ours) == _value(base):
        return "take" if ours is None or ours.settled else "conflict"
    return "conflict"


def _view_text(prop, document):
    if prop is None:
        return None
    parts = []
    for element in prop.iter():
        attributes = {k: fd._number(v) for k, v in element.attrib.items() if k not in ("status", "file")}
        if element in document.files:
            attributes["file"] = document.archive.digest(document.files[element][1])
        parts.append(f"{element.tag} {sorted(attributes.items())}")
    return "\n".join(parts)


def _rename_objects(document, renames):
    """Give objects new names in all places where the document refers to them."""

    def name(text):
        return renames.get(text, text)

    def path(text):  # Body012.Sketch012.Edge1
        return ".".join(name(part) for part in text.split("."))

    word = re.compile(r"(?<![\w.<])(" + "|".join(map(re.escape, renames)) + r")(?=[.#\[])")

    def expression(text):
        return word.sub(lambda m: renames[m.group(1)], text)

    for root in (document.root, document.gui) if document.gui is not None else (document.root,):
        external = {e for x in root.iter("XLink") if x.get("file") for e in x.iter()}
        for element in root.iter():
            if element in external:
                continue
            rules = {
                "Object": (("name", name),),
                "ViewProvider": (("name", name),),
                "Expand": (("name", name),),
                "ObjectDeps": (("Name", name),),
                "Dep": (("Name", name),),
                "Link": (("value", name), ("obj", name), ("sub", path)),
                "LinkSub": (("value", name),),
                "XLink": (("name", name), ("sub", path)),
                "Sub": (("value", path),),
                "Expression": (("expression", expression),),
                "Cell": (("content", expression),),
            }.get(element.tag, ())
            for attribute, change in rules:
                if element.get(attribute):
                    element.set(attribute, change(element.get(attribute)))
    for new in renames.values():
        obj = document.objects()[new]
        if obj.label() in renames:  # the label was the automatic name, too
            obj.properties()["Label"][0].set("value", renames[obj.label()])


# --- writing ---------------------------------------------------------------


def write_document(path, root, gui, files, extra=()):
    """Write an .FCStd file. FreeCAD reads the parts in the order in which the XML files name them."""
    parts, used = [], {"Document.xml", "GuiDocument.xml"}
    for tree in (root, gui):
        group = []
        for element in tree.iter() if tree is not None else ():
            if element not in files:
                continue
            archive, source = files[element]
            name, number = source, 1
            while name in used:  # the sides use the same names for different parts
                name, number = f"m{number}_{source}", number + 1
            used.add(name)
            element.set("file", name)
            group.append((name, archive, source))
        parts.append(group)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as result:
        for tree, name, group in ((root, "Document.xml", parts[0]), (gui, "GuiDocument.xml", parts[1])):
            if tree is None:
                continue
            result.writestr(name, ET.tostring(tree, encoding="utf-8", xml_declaration=True))
            for target, archive, source in group:
                result.writestr(target, archive.read(source))
        for target, archive in extra:
            result.writestr(target, archive.read(target))


def _thumbnail(document):
    return [(n, document.zip) for n in document.zip.namelist() if n.startswith("thumbnails/")]


def recompute(path, name, touched, freecadcmd, timeout=RECOMPUTE_TIMEOUT):
    """Let FreeCAD calculate the merged file again. Return the objects that failed, as text.

    `name` is the file name of the document: an assembly writes it into its bill of materials. freecadcmd saves no view
    settings, so the result takes them from the merged file.
    """
    with tempfile.TemporaryDirectory(prefix="freecad-merge-") as folder:
        source, target, result = (
            Path(folder) / n for n in (Path(name).name, "recomputed/Document.FCStd", "result.json")
        )
        target.parent.mkdir()
        shutil.copyfile(path, source)
        job = {"source": str(source), "target": str(target), "result": str(result), "touched": sorted(touched)}
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
        env["FREECAD_TOOLS_RECOMPUTE"] = json.dumps(job)
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            run = subprocess.run(
                [freecadcmd, str(RECOMPUTE_SCRIPT)],
                env=env,
                capture_output=True,
                timeout=timeout,
                check=False,
                cwd=folder,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise MergeError(f"FreeCAD did not recompute the document: {error}") from error
        if not result.exists() or not target.exists():
            output = (run.stdout + run.stderr).decode(errors="replace").strip().splitlines()
            raise MergeError(f"FreeCAD did not recompute the document: {output[-1] if output else run.returncode}")
        failed = json.loads(result.read_text(encoding="utf-8"))["failed"]
        merged, new = Document(source.read_bytes()), Document(target.read_bytes())
        # The name of the temporary file is now the label of the document
        old_properties, properties = merged.root.find("Properties"), new.root.find("Properties")
        if old_properties is not None and properties is not None:
            index = list(new.root).index(properties)
            new.root.remove(properties)
            new.root.insert(index, new.adopt(old_properties, merged))
        gui = new.adopt(merged.gui, merged) if merged.gui is not None else None
        write_document(path, new.root, gui, new.files, _thumbnail(merged))
        return failed


def merge(base, ours, theirs, output, freecadcmd=None, name=None):
    """Merge the bytes of three documents into the file `output`. Return the Report.

    Without freecadcmd, or if FreeCAD fails, the report has a conflict, because the shapes in the file are out of date.
    """
    job = Merge(base, ours, theirs)
    report = job.run()
    write_document(output, job.ours.root, job.ours.gui, job.ours.files, _thumbnail(job.ours))
    if not report.touched:
        return report
    by_hand = "open the file in FreeCAD, recompute it (Ctrl+R on the document) and save it"
    if freecadcmd is None:
        report.conflicts.append(f"FreeCAD was not found, so the shapes are out of date: {by_hand}")
        return report
    try:
        failed = recompute(output, name or output, report.touched, freecadcmd)
    except (MergeError, fd.FcstdError, ET.ParseError) as error:
        report.conflicts.append(f"{error}. The shapes are out of date: {by_hand}")
        return report
    report.conflicts += [f"{entry} after the merge" for entry in failed]
    return report


def format_report(title, report):
    lines = [f"{title}: {len(report.changes)} changes from theirs, {len(report.conflicts)} conflicts"]
    lines += [f"  {line}" for line in report.changes]
    lines += [f"  note: {line}" for line in report.notes]
    lines += [f"  CONFLICT {line}" for line in report.conflicts]
    if report.conflicts:
        lines.append(
            "The file has ours in each conflict, and all other changes. Edit it in FreeCAD to finish the merge."
        )
    return "\n".join(fd._clean(line) if "\n" in line else line for line in lines) + "\n"


# --- command line ----------------------------------------------------------


def setup_git(all_repositories=False):
    """Register the diff driver and the merge driver."""
    messages = fd.setup_git(all_repositories)
    scope, attributes = fd.git_setup_target(all_repositories)
    command = [Path(sys.executable).as_posix(), Path(__file__).resolve().as_posix(), "--driver"]
    driver = " ".join(shlex.quote(c).replace("%", "%%") for c in command) + " %O %A %B %P"
    fd._git("config", scope, "merge.freecad.name", "FreeCAD documents by object and property")
    fd._git("config", scope, "merge.freecad.driver", driver)
    fd._git("config", scope, "merge.freecad.recursive", "binary")
    messages.append("Set the git merge driver 'freecad'.")
    return messages + [fd.add_attribute(attributes, "merge=freecad", commit=not all_repositories)]


def _parser():
    parser = argparse.ArgumentParser(
        prog="freecad-merge",
        description="Merge two versions of a FreeCAD document that have a common base, by object and property.",
    )
    parser.add_argument("files", nargs="*", metavar="FILE", help="BASE OURS THEIRS")
    parser.add_argument("-o", "--output", metavar="FILE", help="the merged document")
    parser.add_argument("--no-recompute", action="store_true", help="do not start FreeCAD (the shapes are out of date)")
    parser.add_argument("--setup-git", action="store_true", help="make git diff and git merge use these tools")
    parser.add_argument(
        "--global", dest="all_repositories", action="store_true", help="--setup-git for all repositories"
    )
    parser.add_argument("--driver", action="store_true", help="for git: FILE is BASE OURS THEIRS PATH, output to OURS")
    return parser


def main(argv=None):
    """Exit codes: 0 merged, 1 conflicts, 2 wrong call or unreadable file."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s", stream=sys.stderr)
    parser = _parser()
    args = parser.parse_args(argv)
    valid = not args.files if args.setup_git else len(args.files) == 3 + args.driver
    if (
        not valid
        or (args.all_repositories and not args.setup_git)
        or bool(args.output) == (args.driver or args.setup_git)
    ):
        parser.print_usage(sys.stderr)
        logger.error("Give BASE OURS THEIRS -o OUTPUT, or --setup-git.")
        return 2
    try:
        if args.setup_git:
            sys.stdout.write("\n".join(setup_git(args.all_repositories)) + "\n")
            return 0
        base, ours, theirs = (Path(f).read_bytes() for f in args.files[:3])
        title, output = (args.files[3], args.files[1]) if args.driver else (args.output, args.output)
        freecadcmd = None if args.no_recompute else binary_discovery.find_freecadcmd()
        report = merge(base, ours, theirs, output, freecadcmd, title)
    except (fd.FcstdError, ET.ParseError, OSError) as error:
        logger.error("%s", error)
        return 1 if args.driver else 2  # git then keeps ours and reports a conflict
    sys.stderr.write(format_report(title, report))
    return 1 if report.conflicts else 0


if __name__ == "__main__":
    sys.exit(main())
