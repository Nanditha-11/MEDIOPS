import json
import logging
from pathlib import Path
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.types import TypeDecorator, Text

from app.config import get_settings

logger = logging.getLogger("mediops.db")
settings = get_settings()

Base = declarative_base()

DATABASE_MODE = "postgresql"
PGVECTOR_AVAILABLE = False


class EmbeddingVector(TypeDecorator):
    """Uses pgvector Vector(384) when PostgreSQL pgvector is installed, else JSON Text."""

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 384):
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and PGVECTOR_AVAILABLE:
            try:
                from pgvector.sqlalchemy import Vector
                return dialect.type_descriptor(Vector(self.dim))
            except Exception:
                return dialect.type_descriptor(Text())
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql" and PGVECTOR_AVAILABLE:
            return value
        return json.dumps(list(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return None
        return list(value)


def _create_configured_engine():
    global DATABASE_MODE, PGVECTOR_AVAILABLE
    url = settings.DATABASE_URL

    if url.startswith("postgresql"):
        try:
            pg_engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20)
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            try:
                with pg_engine.begin() as conn:
                    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                    has_vec = conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar()
                    PGVECTOR_AVAILABLE = bool(has_vec)
            except Exception as ext_err:
                PGVECTOR_AVAILABLE = False
                logger.warning("pgvector extension unavailable on PostgreSQL (%s); using JSON embedding fallback.", ext_err)
            DATABASE_MODE = "postgresql"
            logger.info("Connected to primary PostgreSQL database.")
            return pg_engine
        except Exception as exc:
            if not settings.ALLOW_SQLITE_DEV_FALLBACK:
                raise RuntimeError(f"PostgreSQL connection failed and fallback disabled: {exc}") from exc
            logger.warning("PostgreSQL unreachable (%s). Using local SQLite dev fallback.", exc)

    backend_dir = Path(__file__).resolve().parent.parent.parent
    sqlite_path = (backend_dir / settings.SQLITE_DEV_PATH).resolve()
    sqlite_url = f"sqlite:///{sqlite_path}"
    DATABASE_MODE = "sqlite_dev"
    sqlite_engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})

    @event.listens_for(sqlite_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return sqlite_engine


engine = _create_configured_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_database_mode() -> str:
    return DATABASE_MODE


def is_pgvector_available() -> bool:
    return PGVECTOR_AVAILABLE
