import csv
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
from typing import Iterable, Optional, Set
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.database.connection import Base

logger = logging.getLogger("mediops.csv_sync")

DEFAULT_CSV_DIR = Path(__file__).resolve().parents[3] / "database_csv"
_MASKED_COLUMNS = {"hashed_password", "otp_hash"}
_LISTENERS_REGISTERED = False


def _format_cell(col_name: str, val) -> str:
    if col_name in _MASKED_COLUMNS and val is not None:
        return "[PROTECTED_HASH]"
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.isoformat()
    return str(val)


def export_table_to_csv(bind_engine: Engine, table_name: str, output_dir: Path = DEFAULT_CSV_DIR) -> int:
    """Export a single SQL table to <output_dir>/<table_name>.csv and return row count."""
    table = Base.metadata.tables.get(table_name)
    if table is None:
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)
    cols = [c.name for c in table.columns]
    if not cols:
        return 0

    quoted_table = bind_engine.dialect.identifier_preparer.quote(table_name)
    quoted_cols = ", ".join(bind_engine.dialect.identifier_preparer.quote(c) for c in cols)
    order_clause = " ORDER BY id ASC" if "id" in cols else ""

    with bind_engine.connect() as conn:
        rows = conn.execute(text(f"SELECT {quoted_cols} FROM {quoted_table}{order_clause}")).fetchall()

    target_file = output_dir / f"{table_name}.csv"
    with target_file.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(cols)
        for row in rows:
            writer.writerow([_format_cell(col_name, val) for col_name, val in zip(cols, row)])
    return len(rows)


def _write_summary_csv(bind_engine: Engine, output_dir: Path = DEFAULT_CSV_DIR) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()
    summary_file = output_dir / "_TABLES_SUMMARY.csv"
    with summary_file.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["table_name", "csv_file", "row_count", "last_synced_at"])
        for tname in sorted(Base.metadata.tables.keys()):
            quoted = bind_engine.dialect.identifier_preparer.quote(tname)
            try:
                with bind_engine.connect() as conn:
                    cnt = conn.execute(text(f"SELECT COUNT(*) FROM {quoted}")).scalar() or 0
            except Exception:
                cnt = 0
            writer.writerow([tname, f"{tname}.csv", cnt, now_iso])


def export_tables_to_csv(
    bind_engine: Engine,
    table_names: Iterable[str],
    output_dir: Path = DEFAULT_CSV_DIR,
) -> None:
    tables = [t for t in sorted(set(table_names)) if t in Base.metadata.tables]
    if not tables:
        return
    for tname in tables:
        try:
            export_table_to_csv(bind_engine, tname, output_dir=output_dir)
        except Exception as exc:
            logger.warning("CSV sync failed for table %s: %s", tname, exc)
    try:
        _write_summary_csv(bind_engine, output_dir=output_dir)
    except Exception as exc:
        logger.warning("CSV summary sync failed: %s", exc)


def export_all_tables_to_csv(bind_engine: Engine, output_dir: Path = DEFAULT_CSV_DIR) -> int:
    """Export all registered SQLAlchemy tables into CSV files inside <output_dir>."""
    all_tables = sorted(Base.metadata.tables.keys())
    export_tables_to_csv(bind_engine, all_tables, output_dir=output_dir)
    return len(all_tables)


def register_csv_sync_listeners() -> None:
    """Auto-sync modified SQLAlchemy tables to CSV after every live DB commit."""
    global _LISTENERS_REGISTERED
    if _LISTENERS_REGISTERED:
        return

    @event.listens_for(Session, "after_flush")
    def _track_dirty_tables(session: Session, _flush_context) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") and not session.info.get("_csv_output_dir"):
            return
        dirty: Set[str] = session.info.setdefault("_csv_dirty_tables", set())
        for obj in list(session.new) + list(session.dirty) + list(session.deleted):
            tname = getattr(obj.__class__, "__tablename__", None)
            if tname:
                dirty.add(tname)

    @event.listens_for(Session, "after_commit")
    def _sync_dirty_tables_to_csv(session: Session) -> None:
        dirty: Set[str] = session.info.pop("_csv_dirty_tables", set())
        custom_dir: Optional[Path] = session.info.get("_csv_output_dir")
        if (os.environ.get("PYTEST_CURRENT_TEST") and not custom_dir) or not dirty:
            return
        export_tables_to_csv(session.get_bind(), dirty, output_dir=custom_dir or DEFAULT_CSV_DIR)

    @event.listens_for(Session, "after_rollback")
    def _clear_dirty_tables(session: Session) -> None:
        session.info.pop("_csv_dirty_tables", None)

    _LISTENERS_REGISTERED = True
