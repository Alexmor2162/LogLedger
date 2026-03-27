"""
SQLite-backed ledger store: invoices, revisions, P&L snapshots.
Default path: data/ledger/ledger.sqlite
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from financial.schemas import InvoiceRecord, PLSnapshot, ProcessingRevision, iso_now


SCHEMA_VERSION = 1


def default_db_path() -> str:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "data", "ledger", "ledger.sqlite")


def default_ledger_images_dir() -> str:
    """Directory where uploaded/processing images are copied for long-term reference."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "data", "ledger", "images")


def is_path_within_ledger_images(file_path: str) -> bool:
    """True if file_path resolves under default_ledger_images_dir() (safe file serving)."""
    base = os.path.abspath(default_ledger_images_dir())
    try:
        fp = os.path.abspath(file_path)
    except OSError:
        return False
    try:
        return os.path.commonpath([base, fp]) == base
    except ValueError:
        return False


class LedgerStore:
    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or default_db_path()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._init_schema()
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def _init_schema(self) -> None:
        conn = self._conn
        assert conn is not None
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS invoices (
                id TEXT PRIMARY KEY,
                source_path TEXT NOT NULL,
                ingested_at TEXT NOT NULL,
                ocr_text_hash TEXT,
                classification_json TEXT,
                structured_fields_json TEXT NOT NULL DEFAULT '{}',
                context_signals_json TEXT NOT NULL DEFAULT '[]',
                machine_pl_stage TEXT NOT NULL,
                pl_stage TEXT NOT NULL,
                user_pl_stage_override TEXT,
                user_tags_json TEXT NOT NULL DEFAULT '[]',
                user_notes TEXT NOT NULL DEFAULT '',
                amounts_extracted_json TEXT NOT NULL DEFAULT '{}',
                text_preview TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_invoices_ingested ON invoices(ingested_at);
            CREATE TABLE IF NOT EXISTS revisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                FOREIGN KEY (invoice_id) REFERENCES invoices(id)
            );
            CREATE INDEX IF NOT EXISTS idx_revisions_invoice ON revisions(invoice_id);
            CREATE TABLE IF NOT EXISTS pl_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period_start TEXT NOT NULL,
                period_end TEXT NOT NULL,
                bucket TEXT NOT NULL,
                total REAL NOT NULL,
                currency TEXT NOT NULL,
                source_invoice_ids_json TEXT NOT NULL,
                computed_at TEXT NOT NULL,
                UNIQUE(period_start, period_end, bucket, currency)
            );
            CREATE INDEX IF NOT EXISTS idx_pl_period ON pl_snapshots(period_start, period_end);
            """
        )
        row = conn.execute("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1").fetchone()
        ver = row[0] if row else 0
        if ver < SCHEMA_VERSION:
            conn.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)", (SCHEMA_VERSION,))
        conn.commit()

    def insert_invoice(self, rec: InvoiceRecord) -> None:
        conn = self.connect()
        conn.execute(
            """
            INSERT INTO invoices (
                id, source_path, ingested_at, ocr_text_hash, classification_json,
                structured_fields_json, context_signals_json, machine_pl_stage, pl_stage,
                user_pl_stage_override, user_tags_json, user_notes, amounts_extracted_json, text_preview
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                rec.id,
                rec.source_path,
                rec.ingested_at,
                rec.ocr_text_hash,
                json.dumps(rec.classification) if rec.classification is not None else None,
                json.dumps(rec.structured_fields),
                json.dumps(rec.context_signals),
                rec.machine_pl_stage,
                rec.pl_stage,
                rec.user_pl_stage_override,
                json.dumps(rec.user_tags),
                rec.user_notes,
                json.dumps(rec.amounts_extracted),
                rec.text_preview,
            ),
        )
        conn.commit()

    def update_invoice(self, rec: InvoiceRecord) -> None:
        conn = self.connect()
        conn.execute(
            """
            UPDATE invoices SET
                source_path=?, ingested_at=?, ocr_text_hash=?, classification_json=?,
                structured_fields_json=?, context_signals_json=?, machine_pl_stage=?, pl_stage=?,
                user_pl_stage_override=?, user_tags_json=?, user_notes=?, amounts_extracted_json=?, text_preview=?
            WHERE id=?
            """,
            (
                rec.source_path,
                rec.ingested_at,
                rec.ocr_text_hash,
                json.dumps(rec.classification) if rec.classification is not None else None,
                json.dumps(rec.structured_fields),
                json.dumps(rec.context_signals),
                rec.machine_pl_stage,
                rec.pl_stage,
                rec.user_pl_stage_override,
                json.dumps(rec.user_tags),
                rec.user_notes,
                json.dumps(rec.amounts_extracted),
                rec.text_preview,
                rec.id,
            ),
        )
        conn.commit()

    def get_invoice(self, invoice_id: str) -> Optional[InvoiceRecord]:
        conn = self.connect()
        row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        if not row:
            return None
        return self._row_to_invoice(row)

    def _row_to_invoice(self, row: sqlite3.Row) -> InvoiceRecord:
        cls = json.loads(row["classification_json"]) if row["classification_json"] else None
        return InvoiceRecord(
            id=row["id"],
            source_path=row["source_path"],
            ingested_at=row["ingested_at"],
            classification=cls,
            structured_fields=json.loads(row["structured_fields_json"] or "{}"),
            context_signals=json.loads(row["context_signals_json"] or "[]"),
            machine_pl_stage=row["machine_pl_stage"],
            pl_stage=row["pl_stage"],
            user_pl_stage_override=row["user_pl_stage_override"],
            user_tags=json.loads(row["user_tags_json"] or "[]"),
            user_notes=row["user_notes"] or "",
            amounts_extracted=json.loads(row["amounts_extracted_json"] or "{}"),
            ocr_text_hash=row["ocr_text_hash"],
            text_preview=row["text_preview"] or "",
        )

    def list_invoices(
        self,
        tag: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 500,
        offset: int = 0,
    ) -> List[InvoiceRecord]:
        conn = self.connect()
        q = "SELECT * FROM invoices WHERE 1=1"
        params: List[Any] = []
        if tag:
            q += """ AND EXISTS (
                SELECT 1 FROM json_each(user_tags_json) WHERE json_each.value = ?
            )"""
            params.append(tag)
        if date_from:
            q += " AND ingested_at >= ?"
            params.append(date_from)
        if date_to:
            q += " AND ingested_at <= ?"
            params.append(date_to)
        q += " ORDER BY ingested_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        rows = conn.execute(q, params).fetchall()
        return [self._row_to_invoice(r) for r in rows]

    def append_revision(self, rev: ProcessingRevision) -> None:
        conn = self.connect()
        conn.execute(
            "INSERT INTO revisions (invoice_id, created_at, payload_json) VALUES (?,?,?)",
            (rev.invoice_id, rev.created_at, json.dumps(rev.payload)),
        )
        conn.commit()

    def list_revisions(self, invoice_id: str) -> List[ProcessingRevision]:
        conn = self.connect()
        rows = conn.execute(
            "SELECT invoice_id, created_at, payload_json FROM revisions WHERE invoice_id=? ORDER BY id ASC",
            (invoice_id,),
        ).fetchall()
        out: List[ProcessingRevision] = []
        for r in rows:
            out.append(
                ProcessingRevision(
                    invoice_id=r["invoice_id"],
                    created_at=r["created_at"],
                    payload=json.loads(r["payload_json"]),
                )
            )
        return out

    def upsert_pl_snapshot(self, snap: PLSnapshot) -> int:
        conn = self.connect()
        computed = snap.computed_at or iso_now()
        conn.execute(
            """
            INSERT INTO pl_snapshots (period_start, period_end, bucket, total, currency, source_invoice_ids_json, computed_at)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(period_start, period_end, bucket, currency) DO UPDATE SET
                total=excluded.total,
                source_invoice_ids_json=excluded.source_invoice_ids_json,
                computed_at=excluded.computed_at
            """,
            (
                snap.period_start,
                snap.period_end,
                snap.bucket,
                snap.total,
                snap.currency,
                json.dumps(snap.source_invoice_ids),
                computed,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM pl_snapshots WHERE period_start=? AND period_end=? AND bucket=? AND currency=?",
            (snap.period_start, snap.period_end, snap.bucket, snap.currency),
        ).fetchone()
        return int(row["id"]) if row else 0

    def list_pl_snapshots(
        self,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[PLSnapshot]:
        conn = self.connect()
        q = "SELECT * FROM pl_snapshots WHERE 1=1"
        params: List[Any] = []
        if date_from:
            q += " AND period_start >= ?"
            params.append(date_from)
        if date_to:
            q += " AND period_end <= ?"
            params.append(date_to)
        q += " ORDER BY period_start, bucket"
        rows = conn.execute(q, params).fetchall()
        return [self._row_to_pl(r) for r in rows]

    def clear_pl_snapshots(self) -> None:
        conn = self.connect()
        conn.execute("DELETE FROM pl_snapshots")
        conn.commit()

    def _row_to_pl(self, row: sqlite3.Row) -> PLSnapshot:
        return PLSnapshot(
            id=row["id"],
            period_start=row["period_start"],
            period_end=row["period_end"],
            bucket=row["bucket"],
            total=float(row["total"]),
            currency=row["currency"],
            source_invoice_ids=json.loads(row["source_invoice_ids_json"] or "[]"),
            computed_at=row["computed_at"],
        )


def new_invoice_id() -> str:
    return f"inv_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"
