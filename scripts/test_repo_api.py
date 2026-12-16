from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

BASE = os.getenv("BIM_BASE", "http://127.0.0.1:8013")
ROOT = Path(__file__).resolve().parents[1] / "testdata" / "IfcSampleFiles"
RESULTS = Path(__file__).resolve().parents[1] / "testdata" / "repo_api_results.jsonl"
PROJECT_NAME = os.getenv("BIM_PROJECT", "IfcSampleFiles Repo Test All")


def main() -> None:
    with httpx.Client(timeout=1800) as client:
        token = client.post(
            f"{BASE}/api/auth/login",
            json={"email": "admin@example.com", "password": "change-me"},
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        projects = client.get(f"{BASE}/api/projects", headers=headers).json()
        project = next((p for p in projects if p["name"] == PROJECT_NAME), None)
        if project is None:
            project = client.post(
                f"{BASE}/api/projects", json={"name": PROJECT_NAME}, headers=headers
            ).json()
        project_id = project["id"]
        print("project", project_id, flush=True)

        files = sorted(ROOT.glob("*.ifc"), key=lambda p: p.stat().st_size)
        with RESULTS.open("w", encoding="utf-8") as out:
            for index, path in enumerate(files, start=1):
                started = time.time()
                record = {"file": path.name, "bytes": path.stat().st_size}
                try:
                    with path.open("rb") as handle:
                        response = client.post(
                            f"{BASE}/api/projects/{project_id}/models",
                            headers=headers,
                            files={"file": (path.name, handle, "application/ifc")},
                        )
                    if response.status_code != 201:
                        record["error"] = response.text[:2000]
                        record["elapsed_sec"] = round(time.time() - started, 2)
                        print(f"[{index}/{len(files)}] {path.name}: HTTP {response.status_code}", flush=True)
                        out.write(json.dumps(record, ensure_ascii=False) + "\n")
                        out.flush()
                        continue
                    model = response.json()
                    record.update(
                        {
                            "model_id": model["id"],
                            "status": model["status"],
                            "schema": model["schema"],
                            "element_count": model["element_count"],
                            "geometry_count": model["geometry_count"],
                            "mapping_complete": model["mapping_complete"],
                            "error": model["error"],
                        }
                    )
                    mapping = client.get(
                        f"{BASE}/api/models/{model['id']}/mapping", headers=headers
                    ).json()
                    record["mapping_entries"] = len(mapping.get("elements", []))
                    record["mapping_nodes"] = sum(
                        1 for item in mapping.get("elements", []) if item.get("node")
                    )
                    record["elapsed_sec"] = round(time.time() - started, 2)
                    print(
                        f"[{index}/{len(files)}] {path.name}: elements={model['element_count']} "
                        f"nodes={model['geometry_count']} mapping={model['mapping_complete']} "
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