"""A small glTF 2.0 reader: triangle meshes with their base colours, pictures and smooth
shading. Skins, animation and compressed models are not read."""

import base64
import json
import math
import struct
from array import array
from pathlib import Path
from urllib.parse import unquote

from .math3d import cross, dot, multiply, normalize, sub

_TYPES = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
_WHOLE = {5121: 255.0, 5123: 65535.0}  # whole numbers that stand for 0 to 1
_WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}
_IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
MAX_VERTICES = 300_000


def _inside(folder, name):
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError(f"{name} is outside the assets folder")
    return path


def _read(path):
    data = path.read_bytes()
    if data[:4] != b"glTF":
        return json.loads(data), None
    length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20:20 + length])
    rest = 20 + length
    binary = None
    if rest + 8 <= len(data):
        size = struct.unpack_from("<I", data, rest)[0]
        binary = data[rest + 8:rest + 8 + size]
    return document, binary


def companions(path):
    """The other files a .gltf file needs, as written inside it."""
    document, _ = _read(Path(path))
    return [unquote(item["uri"]) for kind in ("buffers", "images")
            for item in document.get(kind, ()) if not item.get("uri", "data:").startswith("data:")]


def _matrix(node):
    if "matrix" in node:
        return node["matrix"]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    tx, ty, tz = node.get("translation", (0, 0, 0))
    return [(1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0,
            2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0,
            2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0,
            tx, ty, tz, 1]


def load_mesh(assets, name):
    """(pieces, size). Each piece is (vertices, colour, picture), fitted into a unit cube; size
    is how big the model was. A vertex is a position, a normal and a spot on the picture. The
    picture is (an image file's bytes, whether see-through parts are cut out), or None."""
    folder = Path(assets)
    path = _inside(folder, name)
    document, binary = _read(path)
    missing = set(document.get("extensionsRequired", ())) - {"KHR_materials_unlit"}
    if missing:
        raise ValueError(f"it uses {', '.join(sorted(missing))}; export it without that")

    def load(uri):
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        return _inside(folder, path.parent.relative_to(folder.resolve()) / unquote(uri)).read_bytes()

    buffers = [binary if buffer.get("uri") is None else load(buffer["uri"])
               for buffer in document.get("buffers", ())]
    images = {}

    def values(index):
        accessor = document["accessors"][index]
        view = document["bufferViews"][accessor["bufferView"]]
        code, width = _TYPES[accessor["componentType"]], _WIDTHS[accessor["type"]]
        layout = struct.Struct("<" + code * width)
        stride = view.get("byteStride") or layout.size
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        count = accessor["count"]
        data = buffers[view["buffer"]]
        if not 0 <= count <= MAX_VERTICES or start + stride * (count - 1) + layout.size > len(data):
            raise ValueError("the model data is damaged or too large")
        return [layout.unpack_from(data, start + i * stride) for i in range(count)]

    def picture(material):
        found = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        source = document["textures"][found["index"]].get("source") if found else None
        if source is None:
            return None
        if source not in images:
            image = document["images"][source]
            if "uri" in image:
                images[source] = load(image["uri"])
            else:
                view = document["bufferViews"][image["bufferView"]]
                start = view.get("byteOffset", 0)
                images[source] = buffers[view["buffer"]][start:start + view["byteLength"]]
        return images[source], material.get("alphaMode", "OPAQUE") != "OPAQUE"

    pieces, total = [], 0

    def visit(index, parent, depth):
        nonlocal total
        if depth > 32:
            raise ValueError("the model nests too deeply")
        node = document["nodes"][index]
        matrix = multiply(parent, _matrix(node))
        if "mesh" in node:
            a, b, c = matrix[0:3], matrix[4:7], matrix[8:11]
            # What turns a surface's direction, even where the node stretches or mirrors it.
            sides = cross(b, c), cross(c, a), cross(a, b)
            facing = -1 if dot(a, sides[0]) < 0 else 1
            for primitive in document["meshes"][node["mesh"]]["primitives"]:
                if primitive.get("mode", 4) != 4:
                    continue
                held = primitive["attributes"]
                points = [tuple(a[i] * p[0] + b[i] * p[1] + c[i] * p[2] + matrix[12 + i]
                                for i in range(3)) for p in values(held["POSITION"])]
                normals = [tuple(facing * sum(n[k] * sides[k][i] for k in range(3))
                                 for i in range(3)) for n in values(held["NORMAL"])] \
                    if "NORMAL" in held else []
                spots = held.get("TEXCOORD_0")
                if spots is not None:
                    whole = _WHOLE.get(document["accessors"][spots]["componentType"], 1.0)
                    spots = [(u / whole, 1 - v / whole) for u, v in values(spots)]
                # glTF has y up; here z is up
                points, normals = ([(x, -z, y) for x, y, z in each] for each in (points, normals))
                order = [i[0] for i in values(primitive["indices"])] \
                    if "indices" in primitive else range(len(points))
                total += len(order)
                if total > MAX_VERTICES:
                    raise ValueError("the model has too many triangles")
                colour, looks = (1.0, 1.0, 1.0), None
                if "material" in primitive:
                    material = document["materials"][primitive["material"]]
                    factor = material.get("pbrMetallicRoughness", {}).get("baseColorFactor")
                    if factor:
                        colour = tuple(factor[:3])
                    looks = picture(material) if spots else None
                pieces.append(([points[i] for i in order], [normals[i] for i in order if normals],
                               [spots[i] for i in order if spots], facing, colour, looks))
        for child in node.get("children", ()):
            visit(child, matrix, depth + 1)

    for root in document["scenes"][document.get("scene", 0)]["nodes"]:
        visit(root, _IDENTITY, 0)
    every = [p for points, *_ in pieces for p in points]
    if not every or not all(math.isfinite(c) for p in every for c in p):
        raise ValueError("the model has no usable triangles")
    low = [min(p[i] for p in every) for i in range(3)]
    size = [max(p[i] for p in every) - low[i] or 1.0 for i in range(3)]
    result = []
    for points, normals, spots, facing, colour, looks in pieces:
        data = array("f")
        for first in range(0, len(points) - 2, 3):
            corners = points[first:first + 3]
            flat = cross(sub(corners[1], corners[0]), sub(corners[2], corners[0]))
            for i, corner in enumerate(corners, first):
                normal = normals[i] if normals else tuple(facing * f for f in flat)
                # The normal too is for the squeezed model; drawing it at a size undoes that.
                normal = normalize(tuple(n * s for n, s in zip(normal, size)))
                data.extend((*((c - l) / s - 0.5 for c, l, s in zip(corner, low, size)), *normal,
                             *(spots[i] if spots else (0.0, 0.0))))
        result.append((data, colour, looks))
    return result, tuple(size)
