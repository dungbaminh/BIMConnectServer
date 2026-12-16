from __future__ import annotations

import hashlib
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import create_access_token, get_current_user, hash_password
from .admin import ensure_admin
from .config import DATA_DIR, MAX_UPLOAD_MB, PROJECT_DIR
from .database import Base, SessionLocal, engine, ensure_schema, get_db
from .models import Document, Element, ModelVersion, Project, User
from .schemas import (
    DocumentCreate,
    DocumentOut,
    LoginIn,
    ModelOut,
    ProjectCreate,
    ProjectOut,
    TokenOut,
    UserCreate,
    UserOut,
    UserUpdate,
)
from .storage import (
    document_dir,
    ensure_dirs,
    model_dir,
    project_dir,
    sha256_file,
)
from .worker import enqueue_model_job

WEB_DIST = PROJECT_DIR / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_dirs()
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    ensure_admin()
    yield


app = FastAPI(title="BIM Inspector Server", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _model_out(model: ModelVersion, reused: bool = False) -> ModelOut:
    return ModelOut(
        id=model.id,
        project_id=model.project_id,
        original_filename=model.original_filename,
        sha256=model.sha256,
        status=model.status,
        error=model.error,
        schema=model.schema,
        element_count=model.element_count,
        geometry_count=model.geometry_count,
        mapping_complete=model.mapping_complete,
        family_id=model.family_id,
        is_current=bool(model.is_current),
        reused=reused,
        created_at=model.created_at,
    )


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=404, detail="Not found")


def _accessible_project(
    db: Session, user: User, project_id: str
) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if user.role != "admin" and project.created_by != user.id:
        # Return 404 rather than revealing that another user's project exists.
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _accessible_model(db: Session, user: User, model_id: str) -> ModelVersion:
    model = db.get(ModelVersion, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found")
    _accessible_project(db, user, model.project_id)
    return model


def _project_out(db: Session, project: Project) -> ProjectOut:
    count = db.scalar(
        select(func.count(ModelVersion.id)).where(ModelVersion.project_id == project.id)
    ) or 0
    return ProjectOut(
        id=project.id,
        name=project.name,
        description=project.description,
        created_at=project.created_at,
        model_count=int(count),
    )


@app.post("/api/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    from .auth import authenticate

    user = authenticate(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenOut(access_token=create_access_token(user))


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(id=user.id, email=user.email, role=user.role, is_active=user.is_active)


@app.post("/api/projects", response_model=ProjectOut)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectOut:
    project = Project(name=payload.name, description=payload.description, created_by=user.id)
    db.add(project)
    db.commit()
    db.refresh(project)
    return _project_out(db, project)


@app.get("/api/projects", response_model=list[ProjectOut])
def list_projects(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ProjectOut]:
    query = db.query(Project)
    if user.role != "admin":
        query = query.filter(Project.created_by == user.id)
    projects = query.order_by(Project.created_at.desc()).all()
    return [_project_out(db, project) for project in projects]


@app.get("/api/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectOut:
    project = _accessible_project(db, user, project_id)
    return _project_out(db, project)


@app.get("/api/projects/{project_id}/models", response_model=list[ModelOut])
def list_models(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ModelOut]:
    _accessible_project(db, user, project_id)
    models = (
        db.query(ModelVersion)
        .filter(ModelVersion.project_id == project_id)
        .order_by(ModelVersion.created_at.desc())
        .all()
    )
    return [_model_out(model) for model in models]


@app.post(
    "/api/projects/{project_id}/models",
    response_model=ModelOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_model(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ModelOut:
    project = _accessible_project(db, user, project_id)

    filename = file.filename or "model.ifc"
    if not filename.lower().endswith(".ifc"):
        raise HTTPException(status_code=400, detail="Only .ifc files are supported")

    temp_path = DATA_DIR / "uploads" / f"{uuid.uuid4().hex}.ifc"
    temp_path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with temp_path.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="File too large")
                digest.update(chunk)
                output.write(chunk)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise

    sha256 = digest.hexdigest()
    existing = (
        db.query(ModelVersion)
        .filter(ModelVersion.project_id == project_id, ModelVersion.sha256 == sha256)
        .first()
    )
    if existing is not None:
        temp_path.unlink(missing_ok=True)
        return _model_out(existing, reused=True)

    previous = (
        db.query(ModelVersion)
        .filter(
            ModelVersion.project_id == project_id,
            ModelVersion.original_filename == filename,
        )
        .order_by(ModelVersion.created_at.desc())
        .first()
    )
    family_id = previous.family_id or previous.id if previous else str(uuid.uuid4())
    if previous is not None:
        (
            db.query(ModelVersion)
            .filter(
                ModelVersion.family_id == family_id,
                ModelVersion.is_current.is_(True),
            )
            .update({ModelVersion.is_current: False})
        )

    model = ModelVersion(
        id=str(uuid.uuid4()),
        project_id=project_id,
        family_id=family_id,
        is_current=True,
        original_filename=filename,
        stored_filename="original.ifc",
        sha256=sha256,
        status="processing",
    )
    db.add(model)
    db.commit()
    db.refresh(model)

    target_dir = model_dir(model.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    original_path = target_dir / "original.ifc"
    try:
        os.replace(temp_path, original_path)
    except Exception:
        db.delete(model)
        db.commit()
        temp_path.unlink(missing_ok=True)
        raise

    try:
        enqueue_model_job(
            model_id=model.id,
            ifc_path=str(original_path),
            work_dir=str(target_dir),
        )
    except Exception as exc:
        model.status = "failed"
        model.error = f"Queue/processing startup failed: {exc}"[:4000]
        db.commit()

    db.refresh(model)
    return _model_out(model)


@app.get("/api/models/{model_id}", response_model=ModelOut)
def get_model(
    model_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ModelOut:
    model = _accessible_model(db, user, model_id)
    return _model_out(model)


@app.get("/api/models/{model_id}/elements")
def list_elements(
    model_id: str,
    search: str | None = Query(default=None),
    type_: str | None = Query(default=None, alias="type"),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    model = _accessible_model(db, user, model_id)

    query = db.query(Element).filter(Element.model_id == model_id)
    if search:
        like = f"%{search}%"
        query = query.filter(
            (Element.global_id.ilike(like))
            | (Element.name.ilike(like))
            | (Element.type.ilike(like))
        )
    if type_:
        query = query.filter(Element.type == type_)
    total = query.count()
    items = query.order_by(Element.global_id).offset(offset).limit(limit).all()
    return {
        "items": [
            {
                "global_id": item.global_id,
                "type": item.type,
                "name": item.name,
                "tag": item.tag,
                "psets": item.psets,
                "quantities": item.quantities,
            }
            for item in items
        ],
        "total": total,
    }


@app.get("/api/models/{model_id}/glb")
def get_glb(
    model_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    model = _accessible_model(db, user, model_id)
    if model.status != "ready":
        raise HTTPException(status_code=409, detail=f"Model is {model.status}")
    path = model_dir(model_id) / "model.glb"
    if not path.exists():
        raise HTTPException(status_code=404, detail="GLB not found")
    return FileResponse(path, media_type="model/gltf-binary", filename="model.glb")


@app.get("/api/models/{model_id}/mapping")
def get_mapping(
    model_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    model = _accessible_model(db, user, model_id)
    path = model_dir(model_id) / "mapping.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Mapping not found")
    return FileResponse(path, media_type="application/json")


def _document_out(document: Document) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        project_id=document.project_id,
        parent_id=document.parent_id,
        name=document.name,
        path=document.path,
        type=document.type,
        mime_type=document.mime_type,
        size=document.size,
        sha256=document.sha256,
        created_at=document.created_at,
    )


def _accessible_document(db: Session, user: User, document_id: str) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    _accessible_project(db, user, document.project_id)
    return document


def _document_path(document: Document) -> Path:
    return document_dir(document.id) / (document.stored_filename or "original.bin")


@app.get("/api/admin/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[UserOut]:
    _require_admin(user)
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        UserOut(id=item.id, email=item.email, role=item.role, is_active=item.is_active)
        for item in users
    ]


@app.post("/api/admin/users", response_model=UserOut, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserOut:
    _require_admin(user)
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="Email already exists")
    user_row = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user_row)
    db.commit()
    db.refresh(user_row)
    return UserOut(id=user_row.id, email=user_row.email, role=user_row.role, is_active=user_row.is_active)


@app.patch("/api/admin/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: str,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserOut:
    _require_admin(user)
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.password:
        target.password_hash = hash_password(payload.password)
    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active
    db.commit()
    db.refresh(target)
    return UserOut(id=target.id, email=target.email, role=target.role, is_active=target.is_active)


@app.post("/api/projects/{project_id}/documents/folders", response_model=DocumentOut, status_code=201)
def create_folder(
    project_id: str,
    payload: DocumentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DocumentOut:
    project = _accessible_project(db, user, project_id)
    name = Path(payload.name).name
    if not name or name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid folder name")
    parent = None
    if payload.parent_id:
        parent = db.get(Document, payload.parent_id)
        if parent is None or parent.project_id != project_id or parent.type != "folder":
            raise HTTPException(status_code=400, detail="Invalid parent folder")
    path = f"{parent.path}/{name}" if parent else name
    document = Document(
        id=str(uuid.uuid4()),
        project_id=project.id,
        parent_id=parent.id if parent else None,
        name=name,
        path=path,
        type="folder",
        created_by=user.id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return _document_out(document)


@app.post(
    "/api/projects/{project_id}/documents",
    response_model=DocumentOut,
    status_code=201,
)
async def upload_document(
    project_id: str,
    file: UploadFile = File(...),
    parent_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DocumentOut:
    project = _accessible_project(db, user, project_id)
    parent = None
    if parent_id:
        parent = db.get(Document, parent_id)
        if parent is None or parent.project_id != project.id or parent.type != "folder":
            raise HTTPException(status_code=400, detail="Invalid parent folder")

    filename = Path(file.filename or "document.bin").name
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid file name")
    document_id = str(uuid.uuid4())
    target_dir = document_dir(document_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    extension = Path(filename).suffix.lower()
    stored_name = f"original{extension}"
    target = target_dir / stored_name
    size = 0
    digest = hashlib.sha256()
    try:
        with target.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="File too large")
                digest.update(chunk)
                output.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        target_dir.rmdir(missing_ok=True)
        raise

    document = Document(
        id=document_id,
        project_id=project.id,
        parent_id=parent.id if parent else None,
        name=filename,
        path=f"{parent.path}/{filename}" if parent else filename,
        type="file",
        mime_type=file.content_type,
        size=size,
        sha256=digest.hexdigest(),
        stored_filename=stored_name,
        created_by=user.id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return _document_out(document)


@app.get("/api/projects/{project_id}/documents", response_model=list[DocumentOut])
def list_documents(
    project_id: str,
    parent_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[DocumentOut]:
    project = _accessible_project(db, user, project_id)
    query = db.query(Document).filter(Document.project_id == project.id)
    if parent_id:
        query = query.filter(Document.parent_id == parent_id)
    else:
        query = query.filter(Document.parent_id.is_(None))
    if search:
        like = f"%{search}%"
        query = query.filter(Document.name.ilike(like))
    documents = query.order_by(Document.type.desc(), Document.name.asc()).all()
    return [_document_out(item) for item in documents]


@app.get("/api/documents/{document_id}/download")
def download_document(
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    document = _accessible_document(db, user, document_id)
    if document.type != "file":
        raise HTTPException(status_code=400, detail="Not a file")
    path = _document_path(document)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(path, filename=document.name, media_type=document.mime_type or "application/octet-stream")


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    document = _accessible_document(db, user, document_id)
    children = db.query(Document).filter(Document.parent_id == document.id).all()
    if document.type == "folder" and children:
        raise HTTPException(status_code=400, detail="Folder is not empty")
    path = _document_path(document) if document.type == "file" else None
    db.delete(document)
    db.commit()
    if path and path.exists():
        path.unlink(missing_ok=True)
        try:
            path.parent.rmdir()
        except OSError:
            pass


@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    return {
        "ok": True,
        "models": db.scalar(select(func.count(ModelVersion.id))) or 0,
        "elements": db.scalar(select(func.count(Element.id))) or 0,
    }


if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")