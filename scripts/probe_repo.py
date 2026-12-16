from __future__ import annotations

import json
import struct
import subprocess
import time
from pathlib import Path

import ifcopenshell

ROOT = Path(__file__).resolve().parents[1] / "testdata" / "IfcSampleFiles"
OUT = Path(__file__).resolve().parents[1] / "testdata" / "probe_results.jsonl"
IFCCONVERT = "C:/Users/badun/.bimtools/ifcconvert/IfcConvert.exe"
TMP = Path(__file__).resolve().parents[1] / "testdata" / "probe_tmp"


def glb_nodes(path: Path) -> list[str]:
    data = path.read_bytes()
    offset = 12
    while offset + 8 <= len(data):
        length, chunk_type = struct.unpack("<II", data[offset : offset + 8])
        offset += 8
        chunk = data[offset : offset + length]
        offset += length
        if chunk_type == 0x4E4F534A:
            return [str(n.get("name", "")) for n in json.loads(chunk).get("nodes", [])]
    return []


def main() -> None:
    TMP.mkdir(parents=True, exist_ok=True)
    files = sorted(ROOT.glob("*.ifc"), key=lambda p: p.stat().st_size)
    with OUT.open("w", encoding="utf-8") as out:
        for index, path in enumerate(files, start=1):
            record = {"file": path.name, "bytes": path.stat().st_size}
            started = time.time()
            try:
                model = ifcopenshell.open(str(path))
                elements = list(model.by_type("IfcElement"))
                glb = TMP / f"{index}_{path.stem}.glb"
                completed = subprocess.run(
                    [IFCCONVERT, "-q", "--fail-on-error", str(path), str(glb)],
                    capture_output=True,
                    text=True,
                    timeout=900,
                )
                record["ifc_schema"] = model.schema
                record["element_count"] = len(elements)
                record["convert_returncode"] = completed.returncode
                if completed.returncode != 0:
                    record["error"] = (completed.stderr or completed.stdout)[:2000]
                    record["elapsed_sec"] = round(time.time() - started, 2)
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    out.flush()
                    continue
                nodes = glb_nodes(glb) if glb.exists() else []
                record["geometry_count"] = len(nodes)
                record["mapping_complete_by_count"] = len(nodes) == len(elements)
                record["first_elements"] = [
                    {"global_id": e.GlobalId, "type": e.is_a(), "name": e.Name}
                    for e in elements[:5]
                ]
                record["first_nodes"] = nodes[:5]
                record["elapsed_sec"] = round(time.time() - started, 2)
                print(
                    f"[{index}/{len(files)}] {path.name}: "
                    f"elements={len(elements)} nodes={len(nodes)} "
                    f"mapping_by_count={len(nodes) == len(elements)} "
                    f"time={record['elapsed_sec']}s",
                    flush=True,
                )
            except Exception as exc:
                record["error"] = str(exc)[:2000]
                record["elapsed_sec"] = round(time.time() - started, 2)
                print(f"[{index}/{len(files)}] {path.name}: ERROR {exc}", flush=True)
            finally:
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()


if __name__ == "__main__":
    main()