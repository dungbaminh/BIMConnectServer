from __future__ import annotations

from .config import DATA_DIR, DATABASE_URL

DATA_DIR.mkdir(parents=True, exist_ok=True)

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def ensure_schema() -> None:
    """Add columns introduced after the first release, preserving data."""
    from .models import Document, ModelVersion, Project, User  # noqa: F401

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    additions = {
        "users": {"role": "VARCHAR(32) NOT NULL DEFAULT 'user'"},
        "projects": {"created_by": "VARCHAR(36)"},
        "model_versions": {
            "family_id": "VARCHAR(36)",
            "is_current": "BOOLEAN NOT NULL DEFAULT TRUE",
        },
    }
    with engine.begin() as connection:
        for table, columns in additions.items():
            if table not in existing_tables:
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        # Backfill version/family columns for rows created before this migration.
        if "model_versions" in existing_tables:
            connection.execute(
                text("UPDATE model_versions SET family_id = id WHERE family_id IS NULL")
            )
            connection.execute(
                text("UPDATE model_versions SET is_current = 1 WHERE is_current IS NULL")
            )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()