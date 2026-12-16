from __future__ import annotations

import argparse
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import numpy as np
from scipy.optimize import linear_sum_assignment

IFCCONVERT = "C:/Users/badun/.bimtools/ifcconvert/IfcConvert.exe"


def node_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        # glTF matrices are column-major.
        return np.array(node["matrix"], dtype=float).reshape(4, 4).T

    translation = np.array(node.get("translation", [0.0, 0.0, 0.0]), dtype=float)
    scale = np.array(node.get("scale", [1.0, 1.0, 1.0]), dtype=float)
    rotation = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    x, y, z, w = rotation
    rotation_matrix = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )
    matrix = np.eye(4)
    matrix[:3, :3] = rotation_matrix @ np.diag(scale)
    matrix[:3, 3] = translation
    return matrix


def glb_node_bboxes(path: Path) -> list[dict]:
    data = path.read_bytes()
    offset = 12
    json_chunk = None
    while offset + 8 <= len(data):
        length, chunk_type = struct.unpack("<II", data[offset : offset + 8])
        offset += 8
        chunk = data[offset : offset + length]
        offset += length
        if chunk_type == 0x4E4F534A:
            json_chunk = json.loads(chunk.decode("utf-8"))
            break
    if json_chunk is None:
        return []

    accessors = json_chunk.get("accessors", [])
    meshes = json_chunk.get("meshes", [])
    nodes = json_chunk.get("nodes", [])
    result = []

    for node_index, node in enumerate(nodes):
        mesh_index = node.get("mesh")
        if mesh_index is None:
            continue
        if mesh_index >= len(meshes):
            continue
        for primitive in meshes[mesh_index].get("primitives", []):
            accessor_index = primitive.get("attributes", {}).get("POSITION")
            if accessor_index is None or accessor_index >= len(accessors):
                continue
            accessor = accessors[accessor_index]
            if "min" not in accessor or "max" not in accessor:
                continue
            local_min = np.array(accessor["min"], dtype=float)
            local_max = np.array(accessor["max"], dtype=float)
            corners = np.array(
                [
                    [x, y, z, 1.0]
                    for x in (local_min[0], local_max[0])
                    for y in (local_min[1], local_max[1])
                    for z in (local_min[2], local_max[2])
                ]
            )
            matrix = node_matrix(node)
            world = corners[:, :3] @ matrix[:3, :3].T + matrix[:3, 3]
            result.append(
                {
                    "node": node.get("name", f"node-{node_index}"),
                    "min": world.min(axis=0),
                    "max": world.max(axis=0),
                }
            )
    return result


def element_bboxes(path: Path) -> list[dict]:
    model = ifcopenshell.open(str(path))
    settings = ifcopenshell.geom.settings()
    result = []
    for element in model.by_type("IfcElement"):
        try:
            shape = ifcopenshell.geom.create_shape(settings, element)
            verts = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            if verts.size == 0:
                continue
            matrix = np.array(shape.transformation.matrix, dtype=float).reshape(4, 4).T
            world = verts @ matrix[:3, :3].T + matrix[:3, 3]
            # IfcConvert's GLB output is Y-up. For these samples the conversion
            # is (x, y, z) -> (x, z, -y); applying it lets us compare bboxes.
            world = np.stack([world[:, 0], world[:, 2], -world[:, 1]], axis=1)
            result.append(
                {
                    "global_id": element.GlobalId,
                    "type": element.is_a(),
                    "name": element.Name,
                    "min": world.min(axis=0),
                    "max": world.max(axis=0),
                }
            )
        except Exception:
            continue
    return result


def bbox(item: dict) -> tuple[np.ndarray, np.ndarray]:
    return np.array(item["min"]), np.array(item["max"])


def cost(a: dict, b: dict) -> float:
    amin, amax = bbox(a)
    bmin, bmax = bbox(b)
    acenter = (amin + amax) / 2
    bcenter = (bmin + bmax) / 2
    asize = np.sort(amax - amin)
    bsize = np.sort(bmax - bmin)
    center_distance = float(np.linalg.norm(acenter - bcenter))
    size_distance = float(np.abs(asize - bsize).sum())
    return center_distance + 0.5 * size_distance


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ifc", type=Path)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        glb = Path(tmp) / "model.glb"
        completed = subprocess.run(
            [IFCCONVERT, "-q", "--fail-on-error", str(args.ifc), str(glb)],
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            print(completed.stderr or completed.stdout)
            raise SystemExit(completed.returncode)

        elements = element_bboxes(args.ifc)
        nodes = glb_node_bboxes(glb)
        print(json.dumps({
            "ifc": args.ifc.name,
            "elements_with_geometry": len(elements),
            "nodes": len(nodes),
        }, ensure_ascii=False, indent=2))

        if len(elements) != len(nodes):
            print("COUNT MISMATCH - mapping cannot be complete by count/shape matching")
            return

        matrix = np.array([[cost(a, b) for b in nodes] for a in elements])
        rows, columns = linear_sum_assignment(matrix)
        matched = 0
        for row, column in zip(rows, columns):
            a = elements[row]
            b = nodes[column]
            amin, amax = bbox(a)
            bmin, bmax = bbox(b)
            center_distance = float(np.linalg.norm((amin + amax) / 2 - (bmin + bmax) / 2))
            if center_distance < 1e-6:
                matched += 1
            print(
                f"{a['global_id']} {a['type']} '{a['name']}' -> "
                f"{b['node']} center_distance={center_distance:.6g}"
            )
        print(f"EXACT CENTRE MATCHES: {matched}/{len(elements)}")


if __name__ == "__main__":
    main()