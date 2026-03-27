# Human-in-the-loop governance (research framing)

This prototype treats **governance** as *accountability in the ledger*, not only model accuracy:

- **Machine signals:** OCR text, document classification, progressive P&L stages (`machine_pl_stage`), structured field heuristics, context signals.
- **Human judgment:** Tags, notes, optional P&L stage override — persisted as part of the invoice record and in the revision log.
- **Immutable history:** Ingest creates a durable record; later changes append **revisions** (who/what changed is captured in payload metadata).

## Flow

```mermaid
flowchart LR
  ingest[Ingest_OCR_Classify]
  machine[Machine_stage_and_signals]
  human[Human_tags_notes_stage]
  ledger[(SQLite_ledger)]
  ingest --> machine --> ledger
  human --> ledger
  ledger --> gov[GET_governance_report]
```

## Where it lives in code

| Mechanism | Location |
|-----------|----------|
| Progressive stages | `financial/context.py`, `ProgressivePLStage` in `financial/schemas.py` |
| Review suggestions | `financial/suggestions.py` |
| Ledger + overrides | `financial/ingest.py`, `financial/store.py` |
| Revision log | `revisions` table; included on `GET /ledger/invoices/{id}` |
| Governance bundle | `financial/governance.py` → `build_governance_report` |
| Read-only API | `GET /ledger/invoices/{id}/governance` |

## API (additive)

Returns `{ "governance": { "summary_paragraph", "audit_timeline", "reviewer_checklist", "governance_metadata" } }`.  
Does **not** replace `GET /ledger/invoices/{id}`.

## Limitations (be explicit in papers)

- Amounts and stages are **heuristic** (regex + rules), not audited accounting or GAAP.
- OCR errors propagate; the UI and suggestions flag uncertainty — **verify against the source image** for decisions.
