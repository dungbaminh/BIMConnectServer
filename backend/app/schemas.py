from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: str
    email: str
    role: str = "user"
    is_active: bool


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="user", pattern="^(admin|user)$")


class UserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: str | None = Field(default=None, pattern="^(admin|user)$")
    is_active: bool | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str | None
    created_at: datetime
    model_count: int = 0


class ProjectDetail(ProjectOut):
    pass


class ModelOut(BaseModel):
    id: str
    project_id: str
    original_filename: str
    sha256: str
    status: str
    error: str | None
    schema: str | None
    element_count: int
    geometry_count: int
    mapping_complete: bool
    family_id: str | None = None
    is_current: bool = True
    reused: bool = False
    created_at: datetime


class DocumentOut(BaseModel):
    id: str
    project_id: str
    parent_id: str | None
    name: str
    path: str
    type: str
    mime_type: str | None
    size: int
    sha256: str | None
    created_at: datetime


class DocumentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: str | None = None


class ElementOut(BaseModel):
    global_id: str
    type: str
    name: str | None
    tag: str | None
    psets: dict
    quantities: dict