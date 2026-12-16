from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .config import DATA_DIR


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def project_dir(project_id: str) -> Path:
    return DATA_DIR / "projects" / project_id


def model_dir(model_id: str) -> Path:
    return DATA_DIR / "models" / model_id


def document_dir(document_id: str) -> Path:
    return DATA_DIR / "documents" / document_id


def ensure_dirs() -> None:
    (DATA_DIR / "uploads").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "projects").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "models").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "documents").mkdir(parents=True, exist_ok=True)