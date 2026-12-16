from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session

from .config import REDIS_URL, USE_QUEUE
from .database import SessionLocal
from .ifc_processor import process_model
from .models import Element, ModelVersion


def process_model_job(model_id: str, ifc_path: str, work_dir: str) -> None:
    db: Session = SessionLocal()
    model: ModelVersion | None = None
    try:
        model = db.get(ModelVersion, model_id)
        if model is None:
            raise RuntimeError(f"Model version {model_id} not found")

        model.status = "processing"
        model.error = None
        db.commit()

        summary = process_model(
            Path(ifc_path),
            Path(work_dir),
            model_id,
        )

        # Persist elements so the API can query them without re-opening IFC.
        existing = db.query(Element).filter(Element.model_id == model_id).all()
        for item in existing:
            db.delete(item)
        db.flush()

        mapping = json.loads((Path(work_dir) / "mapping.json").read_text(encoding="utf-8"))
        for item in mapping["elements"]:
            db.add(
                Element(
                    model_id=model_id,
                    global_id=item["global_id"],
                    type=item["type"],
                    name=item.get("name"),
                    tag=item.get("tag"),
                    psets=item.get("psets") or {},
                    quantities=item.get("quantities") or {},
                )
            )

        model.schema = summary["schema"]
        model.element_count = summary["element_count"]
        model.geometry_count = summary["geometry_count"]
        model.mapping_complete = summary["mapping_complete"]
        model.status = "ready"
        model.error = None
        db.commit()
    except Exception as exc:
        db.rollback()
        model = db.get(ModelVersion, model_id)
        if model is not None:
            model.status = "failed"
            model.error = str(exc)[:4000]
            db.commit()
        raise
    finally:
        db.close()


if USE_QUEUE:
    from redis import Redis
    from rq import Queue

    def enqueue_model_job(**kwargs) -> None:
        queue = Queue("bim", connection=Redis.from_url(REDIS_URL))
        queue.enqueue(process_model_job, **kwargs, job_timeout="30m")
else:
    def enqueue_model_job(**kwargs) -> None:
        process_model_job(**kwargs)


if __name__ == "__main__":
    from redis import Redis
    from rq import Queue, Worker

    queue = Queue("bim", connection=Redis.from_url(REDIS_URL))
    Worker([queue]).work()