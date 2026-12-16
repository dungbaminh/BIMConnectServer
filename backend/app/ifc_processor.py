from __future__ import annotations

import json
import os
import struct
import subprocess
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as util_element
import numpy as np

from .config import IFCCONVERT


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, os.PathLike):
        return str(value)
    return value


def _glb_json(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise RuntimeError("Generated file is not a GLB")
    offset = 12
    while offset + 8 <= len(data):
        length, chunk_type = struct.unpack("<II", data[offset : offset + 8])
        offset += 8
        chunk = data[offset : offset + length]
        offset += length
        if chunk_type == 0x4E4F534A:  # JSON
            return json.loads(chunk.decode("utf-8"))
    raise RuntimeError("GLB has no JSON chunk")


def _glb_node_matrix(node: dict[str, Any]) -> np.ndarray:
    if "matrix" in node:
        # glTF matrices are column-major; convert to row-major.
        return np.array(node["matrix"], dtype=float).reshape(4, 4).T

    translation = np.array(node.get("translation", [0.0, 0.0, 0.0]), dtype=float)
    scale = np.array(node.get("scale", [1.0, 1.0, 1.0]), dtype=float)
    x, y, z, w = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    rotation = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )
    matrix = np.eye(4)
    matrix[:3, :3] = rotation @ np.diag(scale)
    matrix[:3, 3] = translation
    return matrix


def _glb_mesh_nodes(path: Path) -> list[dict[str, Any]]:
    """Return one world-space bbox per GLB node that has a mesh."""
    glb = _glb_json(path)
    accessors = glb.get("accessors", [])
    meshes = glb.get("meshes", [])
    nodes = glb.get("nodes", [])
    result: list[dict[str, Any]] = []

    for node_index, node in enumerate(nodes):
        mesh_index = node.get("mesh")
        if mesh_index is None or mesh_index >= len(meshes):
            continue
        mins: list[np.ndarray] = []
        maxs: list[np.ndarray] = []
        for primitive in meshes[mesh_index].get("primitives", []):
            accessor_index = primitive.get("attributes", {}).get("POSITION")
            if accessor_index is None or accessor_index >= len(accessors):
                continue
            accessor = accessors[accessor_index]
            if "min" not in accessor or "max" not in accessor:
                continue
            local_min = np.array(accessor["min"], dtype=float)
            local_max = np.array(accessor["max"], dtype=float)
            mins.append(local_min)
            maxs.append(local_max)

        if not mins:
            continue
        matrix = _glb_node_matrix(node)
        local_min = np.min(np.stack(mins), axis=0)
        local_max = np.max(np.stack(maxs), axis=0)
        corners = np.array(
            [
                [x, y, z, 1.0]
                for x in (local_min[0], local_max[0])
                for y in (local_min[1], local_max[1])
                for z in (local_min[2], local_max[2])
            ]
        )
        world = corners[:, :3] @ matrix[:3, :3].T + matrix[:3, 3]
        result.append(
            {
                "node": str(node.get("name", f"node-{node_index}")),
                "min": world.min(axis=0),
                "max": world.max(axis=0),
            }
        )
    return result


def _element_quantities_map(model: ifcopenshell.file) -> dict[Any, dict[str, Any]]:
    """Map IFC elements to their IfcElementQuantity values (IFC2x3 and IFC4)."""
    result: dict[Any, dict[str, Any]] = {}
    for relation in model.by_type("IfcRelDefinesByProperties"):
        property_definition = getattr(relation, "RelatingPropertyDefinition", None)
        if property_definition is None:
            property_definition = getattr(relation, "RelatingProperty", None)
        if property_definition is None or not property_definition.is_a("IfcElementQuantity"):
            continue
        quantities = getattr(property_definition, "HasQuantities", None)
        if quantities is None:
            quantities = getattr(property_definition, "Quantities", [])
        try:
            values = util_element.get_quantities(quantities)
        except Exception:
            continue
        for element in relation.RelatedObjects:
            result[element] = values
    return result


def _element_bboxes(model: ifcopenshell.file) -> list[dict[str, Any]]:
    """World-space bboxes for IFC elements that actually produce geometry."""
    settings = ifcopenshell.geom.settings()
    result: list[dict[str, Any]] = []
    for element_index, element in enumerate(model.by_type("IfcElement")):
        try:
            shape = ifcopenshell.geom.create_shape(settings, element)
            verts = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            if verts.size == 0:
                continue
            matrix = np.array(shape.transformation.matrix, dtype=float).reshape(4, 4).T
            world = verts @ matrix[:3, :3].T + matrix[:3, 3]
            # IfcConvert writes Y-up GLB. The samples use (x, y, z) -> (x, z, -y).
            world = np.stack([world[:, 0], world[:, 2], -world[:, 1]], axis=1)
            result.append(
                {
                    "element_index": element_index,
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


def _bbox_cost(a: dict[str, Any], b: dict[str, Any]) -> float:
    amin = np.asarray(a["min"], dtype=float)
    amax = np.asarray(a["max"], dtype=float)
    bmin = np.asarray(b["min"], dtype=float)
    bmax = np.asarray(b["max"], dtype=float)
    center_distance = float(np.linalg.norm((amin + amax) / 2 - (bmin + bmax) / 2))
    size_distance = float(
        np.abs(np.sort(amax - amin) - np.sort(bmax - bmin)).sum()
    )
    return center_distance + 0.5 * size_distance


def _match_bboxes(
    element_boxes: list[dict[str, Any]], node_boxes: list[dict[str, Any]]
) -> list[int] | None:
    """Match 1:1 by geometry bbox; return node index per element, or None.

    Counts must be equal. This deliberately does not fall back to array order.
    """
    if len(element_boxes) != len(node_boxes) or not element_boxes:
        return None

    def centers(items: list[dict[str, Any]]) -> np.ndarray:
        return np.array([(item["min"] + item["max"]) / 2 for item in items])

    def sizes(items: list[dict[str, Any]]) -> np.ndarray:
        return np.array([item["max"] - item["min"] for item in items])

    e_centers = centers(element_boxes)
    n_centers = centers(node_boxes)
    e_sizes = sizes(element_boxes)
    n_sizes = sizes(node_boxes)
    median_size = float(np.median(np.maximum(e_sizes.max(axis=1), n_sizes.max(axis=1))))
    cell = max(median_size * 2.0, 1.0)
    threshold = max(0.05, median_size * 0.05)

    # For moderate models an exact assignment is cheap and avoids greedy traps.
    if len(element_boxes) <= 1200:
        from scipy.optimize import linear_sum_assignment

        matrix = np.array(
            [[_bbox_cost(a, b) for b in node_boxes] for a in element_boxes]
        )
        rows, columns = linear_sum_assignment(matrix)
        if float(matrix[rows, columns].max()) > threshold:
            return None
        return [int(node) for node in columns]

    grid: dict[tuple[int, int, int], list[int]] = {}
    for index, center in enumerate(n_centers):
        key = tuple(np.floor(center / cell).astype(int))
        grid.setdefault(key, []).append(index)

    def candidates(index: int) -> list[int]:
        center = e_centers[index]
        base = np.floor(center / cell).astype(int)
        found: set[int] = set()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    found.update(grid.get((base[0] + dx, base[1] + dy, base[2] + dz), []))
        return list(found)

    assigned_nodes: list[int | None] = [None] * len(element_boxes)
    unassigned_nodes = set(range(len(node_boxes)))

    # Start with elements that have the fewest nearby nodes.
    order = sorted(range(len(element_boxes)), key=lambda index: len(candidates(index)))
    for index in order:
        choices = [node for node in candidates(index) if node in unassigned_nodes]
        if not choices:
            choices = list(unassigned_nodes)
        if not choices:
            return None
        node = min(choices, key=lambda node: _bbox_cost(element_boxes[index], node_boxes[node]))
        if _bbox_cost(element_boxes[index], node_boxes[node]) > threshold:
            return None
        assigned_nodes[index] = node
        unassigned_nodes.remove(node)

    return [int(node) for node in assigned_nodes if node is not None]


def process_model(ifc_path: Path, work_dir: Path, model_id: str) -> dict[str, Any]:
    """Extract element metadata and convert geometry to GLB.

    This deliberately keeps the processing synchronous and explicit. A production
    worker should call the same function from a queue; see app/worker.py.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    glb_path = work_dir / "model.glb"
    manifest_path = work_dir / "manifest.json"
    mapping_path = work_dir / "mapping.json"

    model = ifcopenshell.open(str(ifc_path))
    elements: list[dict[str, Any]] = []
    quantity_map = _element_quantities_map(model)

    for element in model.by_type("IfcElement"):
        global_id = element.GlobalId
        if not global_id:
            continue
        psets: dict[str, Any] = {}
        try:
            psets = util_element.get_psets(element)
        except Exception:
            psets = {}
        elements.append(
            {
                "global_id": global_id,
                "type": element.is_a(),
                "name": element.Name,
                "tag": element.Tag,
                "psets": _jsonable(psets or {}),
                "quantities": _jsonable(quantity_map.get(element) or {}),
            }
        )

    cmd = [
        IFCCONVERT,
        "-q",
        "--fail-on-error",
        str(ifc_path),
        str(glb_path),
    ]
    completed = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=int(os.getenv("IFCCONVERT_TIMEOUT_SECONDS", "1800")),
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"IfcConvert failed ({completed.returncode}): "
            f"{completed.stderr or completed.stdout}"
        )
    if not glb_path.exists() or glb_path.stat().st_size == 0:
        raise RuntimeError("IfcConvert produced an empty GLB")

    node_boxes = _glb_mesh_nodes(glb_path)
    node_names = [str(node["node"]) for node in node_boxes]
    # BBox extraction is only worth its cost when a 1:1 mapping is possible.
    element_boxes = _element_bboxes(model) if len(node_boxes) == len(elements) else []

    mapping_nodes: list[int] | None = None
    if len(element_boxes) == len(elements) == len(node_boxes):
        mapping_nodes = _match_bboxes(element_boxes, node_boxes)

    mapping_complete = mapping_nodes is not None
    mapping_by_element: dict[int, str] = {}
    if mapping_complete:
        for element_index, node_index in enumerate(mapping_nodes):
            mapping_by_element[int(element_boxes[element_index]["element_index"])] = node_names[node_index]

    mapping_elements: list[dict[str, Any]] = []
    for element_index, element in enumerate(elements):
        mapping_elements.append(
            {**element, "node": mapping_by_element.get(element_index) if mapping_complete else None}
        )

    if mapping_complete:
        note = "Geometry bounding boxes matched 1:1; no order-based mapping used."
    elif len(node_boxes) != len(elements):
        note = (
            "GLB mesh node count differs from IFC element count; click-to-property mapping "
            "is disabled because sub-components or missing geometry make a 1:1 mapping uncertain."
        )
    else:
        note = "Bounding-box matching could not verify a 1:1 mapping; click-to-property mapping is disabled."

    manifest = {
        "schema": "bim-inspector-model/v1",
        "ifc_file": ifc_path.name,
        "ifc_schema": model.schema,
        "element_count": len(elements),
        "geometry_count": len(node_boxes),
        "mapping_complete": mapping_complete,
        "mapping_note": note,
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    mapping_path.write_text(
        json.dumps(
            {
                "schema": "bim-inspector-mapping/v1",
                "model_id": model_id,
                "complete": mapping_complete,
                "elements": mapping_elements,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return {
        "schema": model.schema,
        "element_count": len(elements),
        "geometry_count": len(node_boxes),
        "mapping_complete": mapping_complete,
    }