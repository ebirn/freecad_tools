"""
freecad_visual.py - Pictures of the changed bodies in a FreeCAD document (freecad-diff --images).

1. Take the shapes of the finished bodies from both files. The documents are not opened.
2. Let FreeCAD align each pair and cut the shapes from each other (fc_shape_diff.py, in freecadcmd).
3. Where FreeCAD fails, compare the meshes with manifold3d.
4. Draw the result with numpy and Pillow. This needs no display.
"""

import json
import logging
import math
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

if __package__:
    from . import binary_discovery
    from . import freecad_diff as fd
    from . import freecad_merge as fm
else:  # run as a script: tools/ is sys.path[0]
    import binary_discovery  # pylint: disable=import-error
    import freecad_diff as fd  # pylint: disable=import-error
    import freecad_merge as fm  # pylint: disable=import-error

logger = logging.getLogger(__name__)

WORKER = Path(__file__).resolve().parent / "fc_shape_diff.py"
STEP_TIMEOUT = 45  # seconds for one body, then the mesh comparison takes over
MAX_BODIES = 12  # rows in one picture
DEFAULT_COLORS = "#1ab333,#e61a1a"  # added, removed

PANEL, CAPTION, MARGIN = (700, 560), 50, 30
SAMPLES = 2  # draw larger and scale down, for smooth edges
GREY, LINE, BACKGROUND = (190, 196, 204), (60, 60, 60), (255, 255, 255)
CLEAR = 0.18  # opacity of one layer of unchanged material
VIEW = np.array([1.0, -1.0, 1.0]) / math.sqrt(3)  # from the body to the camera, as the isometric view of FreeCAD
LIGHT = np.array([0.35, -0.75, 1.0]) / math.sqrt(0.35**2 + 0.75**2 + 1)


@dataclass
class Picture:
    path: Path | None = None  # None: no body has another shape
    notes: list = field(default_factory=list)


def parse_colors(text):
    """Two colours, "ADDED,REMOVED", as names or #rrggbb."""
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 2:
        raise fd.FcstdError(f"--colors needs two colours, ADDED,REMOVED, but got: {text}")
    try:
        return tuple(ImageColor.getrgb(p)[:3] for p in parts)
    except ValueError as error:
        raise fd.FcstdError(f"--colors: {error}") from error


# --- bodies ----------------------------------------------------------------


def _is_body(obj, users):
    """True for a finished part: not a step of another shape, no group, no link, no copy of other parts."""
    kind = obj.type_id
    if kind == "PartDesign::Body":
        return not any(u.type_id.startswith("Part::") and not u.type_id.startswith("Part::Compound") for u in users)
    if not kind.startswith("Part::") or kind.startswith(("Part::Compound", "Part::Part2D")):
        return False
    if kind == "Part::FeaturePython":
        return False
    return not any(
        u.type_id.startswith(("Part::", "PartDesign::")) and not u.type_id.startswith("Part::Compound") for u in users
    )


def bodies(document):
    """{name: (label, archive part of the shape)} of the finished parts."""
    objects, users = document.objects(), {}
    for obj in objects.values():
        for name in fm.link_names(obj.element):
            users.setdefault(name, []).append(obj)
    found = {}
    for name, obj in objects.items():
        shape = obj.properties().get("Shape")
        if shape is None or not _is_body(obj, users.get(name, [])):
            continue
        part = next((document.files[e][1] for e in shape.iter() if e in document.files), None)
        if part and document.zip.getinfo(part).file_size:
            found[name] = (obj.label() or name, part)
    return found


def _write_shapes(folder, old, new):
    """Write the shapes that differ. Return {id: label}."""
    sides = [(side, doc, bodies(doc)) for side, doc in (("old", old), ("new", new))]
    labels = {}
    for name in sorted(set(sides[0][2]) | set(sides[1][2])):
        parts = [(side, doc, found[name]) for side, doc, found in sides if name in found]
        if len(parts) == 2 and len({doc.archive.digest(part) for _, doc, (_, part) in parts}) == 1:
            continue
        key = str(len(labels))
        for side, doc, (_, part) in parts:
            suffix = ".bin" if part.lower().endswith(".bin") else ".brp"
            (folder / f"{key}.{side}{suffix}").write_bytes(doc.zip.read(part))
        labels[key] = parts[-1][2][0]
    return labels


# --- FreeCAD ---------------------------------------------------------------


def _worker(freecadcmd, folder, items, timeout):
    """Run fc_shape_diff.py until it ends, or until one body takes too long."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    env["FREECAD_TOOLS_SHAPE_DIFF"] = json.dumps({"folder": str(folder), "items": items})
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    log = folder / "log.txt"
    with log.open("wb") as output:
        process = subprocess.Popen(
            [freecadcmd, str(WORKER)], env=env, stdin=subprocess.DEVNULL, stdout=output, stderr=output, cwd=folder
        )
        count, since = -1, time.monotonic()
        while process.poll() is None:
            done = len(list(folder.glob("*.json")))
            if done != count:
                count, since = done, time.monotonic()
            if time.monotonic() - since > timeout:
                process.kill()
                process.wait()
                break
            time.sleep(0.1)
    return log.read_text(encoding="utf-8", errors="replace").strip().splitlines()


def compare_shapes(freecadcmd, folder, names, timeout=STEP_TIMEOUT):
    """{id: result} from fc_shape_diff.py. FreeCAD can crash in a cut: then it gets the same body without the cut."""
    results, exact, lost = {}, dict.fromkeys(names, True), set()
    while True:
        items = [{"id": n, "exact": exact[n]} for n in names if n not in results and n not in lost]
        if not items:
            return results
        for started in folder.glob("*.started"):
            started.unlink()
        output = _worker(freecadcmd, folder, items, timeout)
        for item in items:
            path = folder / f"{item['id']}.json"
            if path.exists():
                results[item["id"]] = json.loads(path.read_text(encoding="utf-8"))
            elif (folder / f"{item['id']}.started").exists():
                if item["exact"]:
                    exact[item["id"]] = False
                else:
                    lost.add(item["id"])
                    results[item["id"]] = {"kind": "failed", "error": "FreeCAD crashed"}
        if not any((folder / f"{i['id']}.started").exists() for i in items):
            raise fd.FcstdError(f"FreeCAD did not compare the shapes: {output[-1] if output else 'no output'}")


# --- mesh comparison -------------------------------------------------------


def _solid(points, triangles):
    import manifold3d

    mesh = manifold3d.Mesh(vert_properties=points, tri_verts=triangles)
    mesh.merge()
    try:
        solid = manifold3d.Manifold(mesh)
        valid = solid.status() == manifold3d.Error.NoError
    except Exception:  # version 4 raises an error, version 3 sets the status
        valid = False
    if not valid:
        raise ValueError("the mesh is not closed")
    return solid


def _flat(points, triangles):
    corners = points[triangles]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    return np.concatenate([corners, np.repeat(normal[:, None], 3, axis=1)], axis=2)


def mesh_difference(data):
    """(added, removed, their volumes) from two meshes, without the thin skins that the facets of curves cause."""
    old, new = (_solid(data[f"{s}_points"], data[f"{s}_triangles"]) for s in ("old", "new"))
    surfaces, volumes = [], []
    for difference in (new - old, old - new):
        parts = [
            p
            for p in difference.decompose()
            if p.volume() > 0.05 or (p.volume() > 0.002 and p.volume() > 0.02 * p.surface_area())
        ]
        meshes = [p.to_mesh() for p in parts]
        found = [_flat(np.asarray(m.vert_properties)[:, :3], np.asarray(m.tri_verts)) for m in meshes]
        surfaces.append(np.concatenate([np.zeros((0, 3, 6)), *found]))
        volumes.append(sum(p.volume() for p in parts))
    return (*surfaces, volumes)


# --- drawing ---------------------------------------------------------------


class Camera:
    """An isometric view that fits some triangles into one panel."""

    def __init__(self, surfaces):
        right = np.cross([0, 0, 1], VIEW)
        right = right / np.linalg.norm(right)
        self.axes = np.stack([right, -np.cross(VIEW, right), VIEW])
        points = np.concatenate([s[:, :, :3].reshape(-1, 3) for s in surfaces]) @ self.axes.T
        low, high = points[:, :2].min(0), points[:, :2].max(0)
        self.size = np.array(PANEL) * SAMPLES
        room = self.size - 2 * MARGIN * SAMPLES
        self.scale = float((room / np.maximum(high - low, 1e-6)).min())
        self.offset = self.size / 2 - (low + high) / 2 * self.scale
        self.bias = 1.5 / self.scale  # a line lies on its surface: accept it if it is this much deeper

    def project(self, points):
        """Pixel x, pixel y and height towards the camera in mm."""
        result = points @ self.axes.T
        result[..., :2] = result[..., :2] * self.scale + self.offset
        return result


def _expand(counts):
    """For counts [2, 3]: the owners [0, 0, 1, 1, 1] and the steps [0, 1, 0, 1, 2]."""
    owner = np.repeat(np.arange(len(counts)), counts)
    return owner, np.arange(len(owner)) - np.repeat(np.cumsum(counts) - counts, counts)


def _fragments(camera, surface, batch=2_000_000):
    """For all triangles: (pixel index, height, brightness) of each pixel that they cover."""
    width, height = (int(v) for v in camera.size)
    corners = camera.project(surface[:, :, :3].astype(float))
    normals = surface[:, :, 3:].astype(float)
    # A surface seen from its back side is as bright as from the front
    towards = np.where((normals @ VIEW)[..., None] < 0, -normals, normals)
    light = 0.45 + 0.55 * np.clip(towards @ LIGHT, 0, 1)
    edge_ab, edge_ac = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    area = edge_ab[:, 0] * edge_ac[:, 1] - edge_ab[:, 1] * edge_ac[:, 0]
    # The rows of pixels of each triangle
    top = np.maximum(np.ceil(corners[:, :, 1].min(1) - 0.5), 0).astype(int)
    bottom = np.minimum(np.floor(corners[:, :, 1].max(1) - 0.5), height - 1).astype(int)
    rows = np.maximum(bottom - top + 1, 0)
    rows[np.abs(area) < 1e-9] = 0
    owner, step = _expand(rows)
    y = top[owner] + step
    # In each row: from the leftmost to the rightmost crossing of the edges
    left, right = np.full(len(owner), np.inf), np.full(len(owner), -np.inf)
    for first, second in ((0, 1), (1, 2), (2, 0)):
        start, end = corners[owner, first], corners[owner, second]
        rise = end[:, 1] - start[:, 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            part = (y + 0.5 - start[:, 1]) / rise
            x = start[:, 0] + part * (end[:, 0] - start[:, 0])
        crossed = (rise != 0) & (part >= 0) & (part <= 1)
        left[crossed] = np.minimum(left[crossed], x[crossed])
        right[crossed] = np.maximum(right[crossed], x[crossed])
    none = ~np.isfinite(left)
    left[none], right[none] = 1, 0
    start = np.clip(np.ceil(left - 0.5 - 1e-6), 0, width).astype(int)
    count = np.maximum(np.clip(np.floor(right - 0.5 + 1e-6), -1, width - 1).astype(int) - start + 1, 0)
    groups = np.cumsum(count) // batch
    for group in np.unique(groups):
        chosen = np.flatnonzero((groups == group) & (count > 0))
        row, step = _expand(count[chosen])
        row = chosen[row]
        triangle, x = owner[row], start[row] + step
        px, py = x + 0.5 - corners[triangle, 0, 0], y[row] + 0.5 - corners[triangle, 0, 1]
        ab, ac = edge_ab[triangle], edge_ac[triangle]
        v = (px * ac[:, 1] - py * ac[:, 0]) / area[triangle]
        w = (ab[:, 0] * py - ab[:, 1] * px) / area[triangle]
        shade = light[triangle]
        yield (
            y[row] * width + x,
            corners[triangle, 0, 2] + v * ab[:, 2] + w * ac[:, 2],
            shade[:, 0] + v * (shade[:, 1] - shade[:, 0]) + w * (shade[:, 2] - shade[:, 0]),
        )


def _line_pixels(camera, lines):
    width, height = (int(v) for v in camera.size)
    ends = camera.project(lines.astype(float))
    steps = np.ceil(np.abs(ends[:, 1, :2] - ends[:, 0, :2]).max(1)).astype(int) + 1
    owner, step = _expand(steps)
    part = step / np.maximum(steps - 1, 1)[owner]
    points = ends[owner, 0] + (ends[owner, 1] - ends[owner, 0]) * part[:, None]
    pixels, heights = [], []
    for dx in range(SAMPLES):  # one pixel wide after scaling down
        for dy in range(SAMPLES):
            x, y = np.floor(points[:, 0]).astype(int) + dx, np.floor(points[:, 1]).astype(int) + dy
            inside = (x >= 0) & (x < width) & (y >= 0) & (y < height)
            pixels.append((y * width + x)[inside])
            heights.append(points[inside, 2])
    return np.concatenate(pixels), np.concatenate(heights)


def draw(camera, solid, clear=None, lines=None):
    """One panel. `solid`: [(surface, colour)], `clear`: a surface to look through, `lines`: its edges."""
    width, height = (int(v) for v in camera.size)
    image = np.tile(np.array(BACKGROUND, float), (width * height, 1))
    depth = np.full(width * height, -np.inf)
    for surface, color in solid:
        for pixel, z, light in _fragments(camera, surface):
            nearest = np.full(width * height, -np.inf)
            np.maximum.at(nearest, pixel, z)
            front = (z >= nearest[pixel]) & (z > depth[pixel])
            depth[pixel[front]] = z[front]
            image[pixel[front]] = np.array(color, float) * light[front, None]
    if clear is not None:
        layers, light_sum = np.zeros(width * height), np.zeros(width * height)
        for pixel, z, light in _fragments(camera, clear):
            front = z > depth[pixel] + 0.1 * camera.bias
            layers += np.bincount(pixel[front], minlength=width * height)
            light_sum += np.bincount(pixel[front], weights=light[front], minlength=width * height)
        seen = layers > 0
        rest = (1 - CLEAR) ** layers[seen, None]
        grey = np.array(GREY, float) * (light_sum[seen] / layers[seen])[:, None]
        image[seen] = image[seen] * rest + grey * (1 - rest)
    if lines is not None and len(lines):
        pixel, z = _line_pixels(camera, lines)
        pixel = np.unique(pixel[z > depth[pixel] - camera.bias])
        strength = 0.35 if clear is not None else 0.8
        image[pixel] = image[pixel] * (1 - strength) + np.array(LINE, float) * strength
    picture = Image.fromarray(np.clip(image, 0, 255).astype(np.uint8).reshape(height, width, 3))
    return picture.resize(PANEL, Image.Resampling.LANCZOS)


@dataclass
class Row:
    title: str
    old: dict | None  # surface and lines
    new: dict | None
    added: np.ndarray
    removed: np.ndarray


def _drawable(text):
    """The font of Pillow has no superscript and no letters of many languages."""
    return "".join(c if ord(c) < 256 else "?" for c in text.replace("\u00b3", "3"))


def draw_rows(rows, colors):
    """One line of panels for each body: before, after, difference."""
    width, height = PANEL[0] * 3, PANEL[1] + 2 * CAPTION
    sheet = Image.new("RGB", (width, height * len(rows)), BACKGROUND)
    pen, font = ImageDraw.Draw(sheet), ImageFont.load_default(26)
    for index, row in enumerate(rows):
        top = index * height
        camera = Camera([side["surface"] for side in (row.old, row.new) if side])
        shape = row.new or row.old
        if index:
            pen.line((0, top, width, top), fill=(200, 200, 200), width=2)
        pen.text((12, top + 10), _drawable(row.title), font=font, fill=(0, 0, 0))
        for column, (name, side) in enumerate((("before", row.old), ("after", row.new))):
            pen.text((column * PANEL[0] + 12, top + CAPTION + 10), name, font=font, fill=(90, 90, 90))
            if side:
                panel = draw(camera, [(side["surface"], GREY)], lines=side["lines"])
                sheet.paste(panel, (column * PANEL[0], top + 2 * CAPTION))
        solid = [(row.added, colors[0]), (row.removed, colors[1])]
        panel = draw(camera, [s for s in solid if len(s[0])], clear=shape["surface"], lines=shape["lines"])
        sheet.paste(panel, (2 * PANEL[0], top + 2 * CAPTION))
        left = 2 * PANEL[0] + 12
        for name, color in zip(("added", "removed"), colors, strict=True):
            pen.rectangle((left, top + CAPTION + 13, left + 24, top + CAPTION + 37), fill=color)
            pen.text((left + 34, top + CAPTION + 10), name, font=font, fill=(90, 90, 90))
            left += 60 + int(pen.textlength(name, font=font))
    return sheet


# --- one document ----------------------------------------------------------


def _volume(value):
    return f"{value:.0f}" if value >= 100 else f"{value:.3g}"


def _row(label, result, data, picture):
    """The Row of a body, or None with a note if there is nothing to draw."""
    kind, motion = result["kind"], result.get("motion", "")
    if kind in ("empty", "same"):
        if motion:
            picture.notes.append(f"{label}: same shape, {motion}")
        return None
    if kind == "failed":
        picture.notes.append(f"{label}: no picture, {result['error']}")
        return None
    sides = [
        {"surface": data[f"{s}_surface"], "lines": data[f"{s}_lines"]} if f"{s}_surface" in data else None
        for s in ("old", "new")
    ]
    nothing = np.zeros((0, 3, 6))
    if kind in ("added", "removed"):
        surfaces = (sides[1]["surface"], nothing) if kind == "added" else (nothing, sides[0]["surface"])
        return Row(f"{label}: {'new' if kind == 'added' else 'deleted'} body", *sides, *surfaces)
    if "exact" in result:
        added, removed, volumes = data["added"], data["removed"], result["exact"]
    else:
        try:
            added, removed, volumes = mesh_difference(data)
        except ValueError as error:
            picture.notes.append(f"{label}: changed, but no comparison is possible, {error}")
            return None
    if sum(volumes) < 0.01:
        return None
    changes = [
        f"{_volume(v)} mm\u00b3 {name}" for v, name in zip(volumes, ("added", "removed"), strict=True) if v >= 0.005
    ]
    return Row(f"{label}: " + ", ".join([*changes, *([motion] if motion else [])]), *sides, added, removed)


def find_freecadcmd():
    freecadcmd = binary_discovery.find_freecadcmd()
    if freecadcmd is None:
        raise fd.FcstdError("--images needs FreeCAD. Set FREECAD_CMD to the path of freecadcmd.")
    return freecadcmd


def compare(old, new, path, colors, freecadcmd):
    """Draw the changed bodies between the bytes of two documents into the PNG file `path`. Return a Picture."""
    picture = Picture()
    with tempfile.TemporaryDirectory(prefix="freecad-visual-") as name:
        folder = Path(name)
        labels = _write_shapes(folder, fm.Document(old), fm.Document(new))
        results = compare_shapes(freecadcmd, folder, list(labels)) if labels else {}
        rows = []
        for key, label in labels.items():
            data = {}
            if (folder / f"{key}.npz").exists() and results[key]["kind"] != "failed":
                with np.load(folder / f"{key}.npz") as arrays:
                    data = {n: arrays[n] for n in arrays.files}
            row = _row(fd._clean(label), results[key], data, picture)
            if row and len(rows) < MAX_BODIES:
                rows.append(row)
            elif row:
                picture.notes.append(f"{row.title} (not in the picture)")
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        draw_rows(rows, colors).save(path, optimize=True)
        picture.path = path
    return picture
