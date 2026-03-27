"""
CLI for semantic retrieval:
- index: process images and persist FAISS index
- search: query using natural language
- status: show number of indexed items
- ledger: invoice history, tags, P&L rollup, CSV export
"""

from __future__ import annotations

import argparse
import json
import os
from typing import List

from financial.export_csv import default_exports_dir, export_invoices_csv, export_pl_from_store
from financial.rollup import recompute_and_store_pl
from financial.store import LedgerStore, default_db_path
from pipeline.document_processor import DocumentProcessor


def cmd_status(index_path: str) -> None:
    processor = DocumentProcessor(index_path=index_path)
    # Force load
    processor._load_or_create_index()
    size = processor._index.get_size() if processor._index is not None else 0
    print(f"{size} document(s) indexed")


def cmd_index(image_path: str, index_path: str, document_id: str | None) -> None:
    processor = DocumentProcessor(index_path=index_path)
    # Index single file with deterministic id
    result = processor.process_document(image_path=image_path, return_embedding=True, return_classification=True)
    doc_id = document_id
    if doc_id is None:
        # Derive from filename stem
        from pathlib import Path

        doc_id = Path(image_path).stem
    processor.index_document(result, document_id=doc_id)
    processor.save_index()
    print(f"Indexed: {image_path}")


def _ledger_store(db_path: str | None) -> LedgerStore:
    return LedgerStore(db_path or default_db_path())


def cmd_ledger_list(db_path: str | None, tag: str | None, date_from: str | None, date_to: str | None) -> None:
    store = _ledger_store(db_path)
    rows = store.list_invoices(tag=tag, date_from=date_from, date_to=date_to, limit=500)
    for r in rows:
        tags = ",".join(r.user_tags) if r.user_tags else ""
        print(f"{r.id}\t{r.ingested_at}\t{r.pl_stage}\t{tags}\t{r.source_path[:60]}")


def cmd_ledger_show(db_path: str | None, invoice_id: str) -> None:
    store = _ledger_store(db_path)
    rec = store.get_invoice(invoice_id)
    if not rec:
        print("Not found")
        return
    print(json.dumps(rec.to_dict(), indent=2))


def cmd_ledger_tag(
    db_path: str | None,
    invoice_id: str,
    tags: List[str],
    notes: str | None,
    status: str | None,
) -> None:
    from financial.ingest import apply_user_patch

    store = _ledger_store(db_path)
    utags = None
    if tags or status:
        utags = list(tags) + ([status] if status else [])
    rec = apply_user_patch(store, invoice_id, user_tags=utags, user_notes=notes)
    if not rec:
        print("Not found")
        return
    print(f"Updated {invoice_id}: tags={rec.user_tags}")


def cmd_ledger_export_invoices(
    db_path: str | None,
    out: str,
    tag: str | None,
    date_from: str | None,
    date_to: str | None,
) -> None:
    store = _ledger_store(db_path)
    path = export_invoices_csv(store, out, tag=tag, date_from=date_from, date_to=date_to)
    print(path)


def cmd_ledger_export_pl(db_path: str | None, out: str, date_from: str | None, date_to: str | None) -> None:
    store = _ledger_store(db_path)
    path = export_pl_from_store(store, out, date_from=date_from, date_to=date_to)
    print(path)


def cmd_ledger_rollup(db_path: str | None, currency: str) -> None:
    store = _ledger_store(db_path)
    snaps = recompute_and_store_pl(store, default_currency=currency)
    print(f"Stored {len(snaps)} snapshot row(s).")


def cmd_ledger_ingest(db_path: str | None, image_path: str, persist: bool) -> None:
    proc = DocumentProcessor()
    result = proc.process_document(
        image_path,
        return_embedding=False,
        return_classification=True,
        include_financial=True,
        persist_ledger=persist,
        ledger_db_path=db_path,
    )
    fin = result.get("financial") or {}
    print(json.dumps(fin, indent=2, default=str))


def cmd_search(query: str, k: int, index_path: str) -> None:
    processor = DocumentProcessor(index_path=index_path)
    processor._load_or_create_index()
    results = processor.search_similar(query_text=query, k=k)
    if not results:
        print("No similar documents found (or index is empty).")
        return
    for i, r in enumerate(results, 1):
        doc_id = r.get("document_id", "unknown")
        dist = r.get("distance", "N/A")
        label = None
        if r.get("classification"):
            label = r["classification"].get("label")
        print(f"{i}. id={doc_id} distance={dist} type={label}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Logistics retrieval CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="Show FAISS index size")
    p_status.add_argument("--index-path", default="retrieval/index.faiss")

    p_index = sub.add_parser("index", help="Index a single image")
    p_index.add_argument("image_path")
    p_index.add_argument("--index-path", default="retrieval/index.faiss")
    p_index.add_argument("--document-id", default=None)

    p_search = sub.add_parser("search", help="Search similar documents")
    p_search.add_argument("query")
    p_search.add_argument("--k", type=int, default=5)
    p_search.add_argument("--index-path", default="retrieval/index.faiss")

    p_ledger = sub.add_parser("ledger", help="Financial ledger (SQLite)")
    ledger_sub = p_ledger.add_subparsers(dest="ledger_cmd", required=True)

    p_ll = ledger_sub.add_parser("list", help="List invoices")
    p_ll.add_argument("--db-path", default=None, help="Override data/ledger/ledger.sqlite")
    p_ll.add_argument("--tag", default=None)
    p_ll.add_argument("--from", dest="date_from", default=None)
    p_ll.add_argument("--to", dest="date_to", default=None)

    p_ls = ledger_sub.add_parser("show", help="Show one invoice JSON")
    p_ls.add_argument("--db-path", default=None)
    p_ls.add_argument("invoice_id")

    p_lt = ledger_sub.add_parser("tag", help="Set user tags / notes")
    p_lt.add_argument("--db-path", default=None)
    p_lt.add_argument("invoice_id")
    p_lt.add_argument("--tags", nargs="*", default=[], help="Tag strings")
    p_lt.add_argument("--notes", default=None)
    p_lt.add_argument("--status", default=None, help="Convenience: extra tag (e.g. reviewed)")

    p_lei = ledger_sub.add_parser("export-invoices", help="Export invoices CSV")
    p_lei.add_argument("--db-path", default=None)
    p_lei.add_argument("--out", default=os.path.join(default_exports_dir(), "invoices.csv"))
    p_lei.add_argument("--tag", default=None)
    p_lei.add_argument("--from", dest="date_from", default=None)
    p_lei.add_argument("--to", dest="date_to", default=None)

    p_lep = ledger_sub.add_parser("export-pl", help="Export P&L snapshots CSV")
    p_lep.add_argument("--db-path", default=None)
    p_lep.add_argument("--out", default=os.path.join(default_exports_dir(), "pl_history.csv"))
    p_lep.add_argument("--from", dest="date_from", default=None)
    p_lep.add_argument("--to", dest="date_to", default=None)

    p_lr = ledger_sub.add_parser("rollup", help="Recompute P&L snapshots from invoices")
    p_lr.add_argument("--db-path", default=None)
    p_lr.add_argument("--currency", default="USD")

    p_ling = ledger_sub.add_parser("ingest", help="Run OCR+classify+financial on an image (optional persist)")
    p_ling.add_argument("--db-path", default=None)
    p_ling.add_argument("image_path")
    p_ling.add_argument("--persist", action="store_true", help="Persist invoice to ledger DB")

    args = parser.parse_args()

    if args.cmd == "status":
        cmd_status(index_path=args.index_path)
    elif args.cmd == "index":
        cmd_index(image_path=args.image_path, index_path=args.index_path, document_id=args.document_id)
    elif args.cmd == "search":
        cmd_search(query=args.query, k=args.k, index_path=args.index_path)
    elif args.cmd == "ledger":
        if args.ledger_cmd == "list":
            cmd_ledger_list(
                db_path=args.db_path,
                tag=args.tag,
                date_from=args.date_from,
                date_to=args.date_to,
            )
        elif args.ledger_cmd == "show":
            cmd_ledger_show(db_path=args.db_path, invoice_id=args.invoice_id)
        elif args.ledger_cmd == "tag":
            cmd_ledger_tag(
                db_path=args.db_path,
                invoice_id=args.invoice_id,
                tags=list(args.tags),
                notes=args.notes,
                status=args.status,
            )
        elif args.ledger_cmd == "export-invoices":
            cmd_ledger_export_invoices(
                db_path=args.db_path,
                out=args.out,
                tag=args.tag,
                date_from=args.date_from,
                date_to=args.date_to,
            )
        elif args.ledger_cmd == "export-pl":
            cmd_ledger_export_pl(
                db_path=args.db_path,
                out=args.out,
                date_from=args.date_from,
                date_to=args.date_to,
            )
        elif args.ledger_cmd == "rollup":
            cmd_ledger_rollup(db_path=args.db_path, currency=args.currency)
        elif args.ledger_cmd == "ingest":
            cmd_ledger_ingest(db_path=args.db_path, image_path=args.image_path, persist=args.persist)


if __name__ == "__main__":
    main()

