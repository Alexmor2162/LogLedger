import React from "react";

/** Human-readable labels for known backend keys */
const FIELD_LABELS = {
  invoice_number: "Invoice / receipt #",
  date: "Document date",
  total_amount: "Total amount",
  vendor_name: "Vendor / seller",
  customer_name: "Customer / bill to",
  largest_amount_value: "Largest amount (numeric)",
  largest_amount_raw: "Largest amount (raw text)",
  total_amount_heuristic: "Total from heuristic",
  labeled_amounts: "Line items (detected)",
};

function titleCaseKey(key) {
  return String(key)
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatScalar(v) {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return String(v);
}

/**
 * Structured fields from OCR heuristics — table layout, not JSON.
 */
export function StructuredFieldsPanel({ fields }) {
  const data = fields && typeof fields === "object" ? fields : {};
  const keys = Object.keys(data);
  if (keys.length === 0) {
    return <p className="extractedEmpty">No structured fields extracted for this document.</p>;
  }

  const priority = [
    "invoice_number",
    "date",
    "total_amount",
    "vendor_name",
    "customer_name",
    "largest_amount_value",
    "largest_amount_raw",
  ];
  const ordered = [
    ...priority.filter((k) => k in data),
    ...keys
      .filter(
        (k) =>
          !priority.includes(k) &&
          k !== "labeled_amounts" &&
          k !== "total_amount_heuristic"
      )
      .sort(),
  ];

  const labeled = Array.isArray(data.labeled_amounts) ? data.labeled_amounts : null;

  return (
    <div className="extractedBlock">
      <dl className="extractedDl">
        {ordered.map((key) => {
          const val = data[key];
          if (val === null || val === undefined || val === "") return null;
          if (key === "labeled_amounts" || key === "total_amount_heuristic") return null;
          if (typeof val === "object") return null;
          const label = FIELD_LABELS[key] || titleCaseKey(key);
          const isHeuristic = key.includes("heuristic") || data.total_amount_heuristic === true;
          return (
            <div className="extractedRow" key={key}>
              <dt>{label}</dt>
              <dd>
                {formatScalar(val)}
                {isHeuristic && key === "total_amount" && (
                  <span className="extractedBadge">heuristic</span>
                )}
              </dd>
            </div>
          );
        })}
      </dl>

      {data.total_amount_heuristic === true && (
        <p className="extractedHint">Total amount may be inferred when OCR splits lines — verify on the image.</p>
      )}

      {labeled && labeled.length > 0 && (
        <div className="extractedSubsection">
          <h4 className="extractedSubhead">{FIELD_LABELS.labeled_amounts}</h4>
          <div className="tableWrap extractedTableWrap">
            <table className="table extractedTable">
              <thead>
                <tr>
                  <th>Description</th>
                  <th>Amount</th>
                </tr>
              </thead>
              <tbody>
                {labeled.map((row, i) => (
                  <tr key={i}>
                    <td>{row.label || row.raw || "—"}</td>
                    <td className="mono">
                      {row.amount != null ? Number(row.amount).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Any remaining nested objects (excluding labeled_amounts) */}
      {ordered.map((key) => {
        const val = data[key];
        if (val === null || val === undefined) return null;
        if (typeof val !== "object" || Array.isArray(val)) return null;
        return (
          <div className="extractedSubsection" key={`obj-${key}`}>
            <h4 className="extractedSubhead">{FIELD_LABELS[key] || titleCaseKey(key)}</h4>
            <dl className="extractedDl extractedDlCompact">
              {Object.entries(val).map(([k, v]) => (
                <div className="extractedRow" key={k}>
                  <dt>{titleCaseKey(k)}</dt>
                  <dd>{formatScalar(v)}</dd>
                </div>
              ))}
            </dl>
          </div>
        );
      })}
    </div>
  );
}

function confidencePct(c) {
  const n = Number(c);
  if (Number.isNaN(n)) return 0;
  return Math.round(Math.min(1, Math.max(0, n)) * 100);
}

/**
 * Machine context signals — cards with confidence bar.
 */
export function ContextSignalsPanel({ signals }) {
  const list = Array.isArray(signals) ? signals : [];
  if (list.length === 0) {
    return <p className="extractedEmpty">No context signals for this document.</p>;
  }

  return (
    <ul className="signalList">
      {list.map((s, i) => {
        const pct = confidencePct(s.confidence);
        return (
          <li className="signalCard" key={`${s.code}-${i}`}>
            <div className="signalCardTop">
              <span className="signalLabel">{s.label || s.code}</span>
              {s.code && <span className="signalCode">{s.code}</span>}
            </div>
            <div className="signalMeter" role="img" aria-label={`Confidence ${pct} percent`}>
              <div className="signalMeterFill" style={{ width: `${pct}%` }} />
            </div>
            <div className="signalMeta">
              <span className="signalPct">{pct}%</span>
              {s.detail ? <span className="signalDetail">{s.detail}</span> : null}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function ClassificationCard({ classification }) {
  if (!classification || typeof classification !== "object") {
    return <p className="extractedEmpty">No classification output.</p>;
  }
  const label = classification.label ?? "—";
  const conf = classification.confidence;
  const pct = conf != null ? confidencePct(conf) : null;

  return (
    <div className="classificationCard">
      <div className="classificationMain">
        <span className="classificationLabel">{String(label)}</span>
        {pct != null && (
          <>
            <div className="signalMeter classificationMeter" role="img" aria-label={`Confidence ${pct} percent`}>
              <div className="signalMeterFill" style={{ width: `${pct}%` }} />
            </div>
            <span className="signalPct">{pct}%</span>
          </>
        )}
      </div>
    </div>
  );
}

/**
 * Heuristic amounts blob (rollup / largest / etc.)
 */
export function AmountsExtractedPanel({ amounts }) {
  const data = amounts && typeof amounts === "object" ? amounts : {};
  const keys = Object.keys(data);
  if (keys.length === 0) return null;
  const hasValue = keys.some((k) => {
    const v = data[k];
    if (v === null || v === undefined || v === "") return false;
    if (typeof v === "object" && v !== null && !Array.isArray(v) && Object.keys(v).length === 0) return false;
    return true;
  });
  if (!hasValue) return null;

  return (
    <div className="extractedBlock">
      <h4 className="sectionTitle extractedSectionTitle">Amounts (parsed)</h4>
      <dl className="extractedDl">
        {keys.sort().map((key) => {
          const val = data[key];
          if (val === null || val === undefined || val === "") return null;
          if (typeof val === "object") {
            return (
              <div className="extractedRow" key={key}>
                <dt>{titleCaseKey(key)}</dt>
                <dd className="mono">{JSON.stringify(val)}</dd>
              </div>
            );
          }
          return (
            <div className="extractedRow" key={key}>
              <dt>{titleCaseKey(key)}</dt>
              <dd>{formatScalar(val)}</dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}

/**
 * Governance audit timeline — readable list, not JSON array dump.
 */
export function AuditTimelinePanel({ items }) {
  const list = Array.isArray(items) ? items : [];
  if (list.length === 0) {
    return <p className="extractedEmpty">No revision history.</p>;
  }

  return (
    <ol className="auditTimeline">
      {list.map((ev, i) => (
        <li className="auditItem" key={i}>
          <div className="auditTime">{ev.created_at ? String(ev.created_at).replace("T", " ").slice(0, 19) : "—"}</div>
          <div className="auditBody">
            <p className="auditDesc">{ev.description || "Event"}</p>
            {ev.payload_summary && Object.keys(ev.payload_summary).length > 0 && (
              <dl className="extractedDl extractedDlCompact auditPayload">
                {Object.entries(ev.payload_summary).map(([k, v]) => (
                  <div className="extractedRow" key={k}>
                    <dt>{titleCaseKey(k)}</dt>
                    <dd>{typeof v === "object" ? JSON.stringify(v) : formatScalar(v)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
