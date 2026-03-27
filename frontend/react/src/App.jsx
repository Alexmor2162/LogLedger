import React, { useEffect, useMemo, useState } from "react";
import {
  fetchJson,
  fetchInvoiceImageObjectUrl,
  getApiBaseUrl,
  ingestUpload,
  downloadUrl,
} from "./api.js";
import {
  StructuredFieldsPanel,
  ContextSignalsPanel,
  ClassificationCard,
  AmountsExtractedPanel,
  AuditTimelinePanel,
} from "./ExtractedDataViews.jsx";

const STAGE_OPTIONS = [
  "unknown",
  "logistics_doc",
  "invoice_like",
  "has_date_and_total",
  "pl_keywords",
  "line_items_suspected",
];

function TabButton({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      className={active ? "tabBtn tabBtnActive" : "tabBtn"}
      type="button"
    >
      {children}
    </button>
  );
}

function ErrorBox({ message }) {
  if (!message) return null;
  return <div className="errorBox">{message}</div>;
}

export default function App() {
  const [tab, setTab] = useState("ingest"); // ingest | ledger | pnl

  // API base
  const [apiBusy, setApiBusy] = useState(false);
  const [error, setError] = useState("");

  // Ingest form
  const [file, setFile] = useState(null);
  const [ingestResult, setIngestResult] = useState(null);

  // Ledger list
  const [tagFilter, setTagFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [invoices, setInvoices] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [selected, setSelected] = useState(null);

  // Patch form
  const [patchTags, setPatchTags] = useState("");
  const [patchNotes, setPatchNotes] = useState("");
  const [patchStage, setPatchStage] = useState("");

  // P&L snapshots
  const [pnlFrom, setPnlFrom] = useState("");
  const [pnlTo, setPnlTo] = useState("");
  const [snapshots, setSnapshots] = useState([]);
  const [rollupCurrency, setRollupCurrency] = useState("USD");
  const [invoiceImageUrl, setInvoiceImageUrl] = useState(null);
  const [governance, setGovernance] = useState(null);
  const [apiHealth, setApiHealth] = useState("checking");

  const tagsParsed = useMemo(() => {
    return patchTags
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }, [patchTags]);

  async function refreshLedger() {
    setError("");
    setApiBusy(true);
    try {
      const params = new URLSearchParams();
      if (tagFilter.trim()) params.set("tag", tagFilter.trim());
      if (dateFrom.trim()) params.set("from", dateFrom.trim());
      if (dateTo.trim()) params.set("to", dateTo.trim());

      const qs = params.toString();
      const path = `/ledger/invoices${qs ? `?${qs}` : ""}`;
      const data = await fetchJson(path);
      const list = data.invoices || [];
      setInvoices(list);
      if (!selectedId && list.length > 0) setSelectedId(list[0].id);
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setApiBusy(false);
    }
  }

  async function refreshSelected(id) {
    if (!id) return;
    setError("");
    setApiBusy(true);
    try {
      const data = await fetchJson(`/ledger/invoices/${encodeURIComponent(id)}`);
      setSelected(data.invoice);
      const inv = data.invoice;
      setPatchTags((inv.user_tags || []).join(", "));
      setPatchNotes(inv.user_notes || "");
      setPatchStage(inv.pl_stage || "");
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setApiBusy(false);
    }
  }

  async function submitIngest() {
    if (!file) {
      setError("Please choose a document image to classify.");
      return;
    }
    setError("");
    setApiBusy(true);
    setIngestResult(null);
    try {
      const res = await ingestUpload(file, { persist_ledger: true });
      setIngestResult(res);
      const newId = res?.financial?.invoice_record?.id;
      if (newId) {
        setSelectedId(newId);
        setTab("ledger");
        await refreshSelected(newId);
        await refreshLedger();
      }
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setApiBusy(false);
    }
  }

  async function submitPatch() {
    if (!selectedId) return;
    setError("");
    setApiBusy(true);
    try {
      // Only send fields the user actually entered; leaving a field blank should not erase stored values.
      const body = {};
      if (patchTags.trim() !== "") body.user_tags = tagsParsed;
      if (patchNotes.trim() !== "") body.user_notes = patchNotes;
      if (patchStage.trim() !== "") body.pl_stage = patchStage;
      const data = await fetchJson(`/ledger/invoices/${encodeURIComponent(selectedId)}`, {
        method: "PATCH",
        body,
      });
      // Re-load selection + ledger
      await refreshSelected(selectedId);
      await refreshLedger();
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setApiBusy(false);
    }
  }

  async function runRollup() {
    setError("");
    setApiBusy(true);
    try {
      await fetchJson(`/ledger/rollup`, {
        method: "POST",
        body: { default_currency: rollupCurrency || "USD" },
      });
      setTab("pnl");
      await refreshSnapshots();
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setApiBusy(false);
    }
  }

  async function refreshSnapshots() {
    setError("");
    setApiBusy(true);
    try {
      const params = new URLSearchParams();
      if (pnlFrom.trim()) params.set("from", pnlFrom.trim());
      if (pnlTo.trim()) params.set("to", pnlTo.trim());
      const path = `/ledger/pl?${params.toString()}`;
      const data = await fetchJson(path === "/ledger/pl?" ? "/ledger/pl" : path);
      setSnapshots(data.snapshots || []);
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setApiBusy(false);
    }
  }

  function onSelectInvoice(id) {
    setSelectedId(id);
    refreshSelected(id);
  }

  useEffect(() => {
    refreshLedger();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setGovernance(null);
      return undefined;
    }
    let cancelled = false;
    fetchJson(`/ledger/invoices/${encodeURIComponent(selectedId)}/governance`)
      .then((d) => {
        if (!cancelled) setGovernance(d.governance || null);
      })
      .catch(() => {
        if (!cancelled) setGovernance(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  useEffect(() => {
    const base = getApiBaseUrl();
    let cancelled = false;
    fetch(`${base}/health`)
      .then((r) => {
        if (!cancelled) setApiHealth(r.ok ? "ok" : "fail");
      })
      .catch(() => {
        if (!cancelled) setApiHealth("fail");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setInvoiceImageUrl(null);
      return undefined;
    }
    let alive = true;
    (async () => {
      try {
        const url = await fetchInvoiceImageObjectUrl(selectedId);
        if (!alive) {
          URL.revokeObjectURL(url);
          return;
        }
        setInvoiceImageUrl(url);
      } catch {
        if (alive) setInvoiceImageUrl(null);
      }
    })();
    return () => {
      alive = false;
      setInvoiceImageUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
    };
  }, [selectedId]);

  return (
    <div className="appRoot">
      <div className="statusStrip">
        <strong>Classifier service</strong> · API base <code>{getApiBaseUrl()}</code>
        {" · "}
        {apiHealth === "checking" && "Checking backend…"}
        {apiHealth === "ok" && <span className="statusOk">Backend online</span>}
        {apiHealth === "fail" && (
          <span className="statusFail">
            Backend offline — run <code>python3 launch_app.py --api --reload</code> (port 8000)
          </span>
        )}
      </div>

      <header className="hero">
        <div className="heroInner">
          <div className="heroBadge">Intelligent logistics documents · prototype</div>
          <h1 className="appTitle">Logistics Document Classifier</h1>
          <p className="heroSubtitle">
            OCR extraction, document-type classification, and progressive financial context — unified
            pipeline for invoices, receipts, and shipping paperwork.
          </p>
        </div>
      </header>

      <nav className="tabBar" aria-label="Primary modules">
        <TabButton active={tab === "ingest"} onClick={() => setTab("ingest")}>
          Classify &amp; ingest
        </TabButton>
        <TabButton active={tab === "ledger"} onClick={() => setTab("ledger")}>
          Document library
        </TabButton>
        <TabButton active={tab === "pnl"} onClick={() => setTab("pnl")}>
          P&amp;L rollups
        </TabButton>
      </nav>

      <main className="main">
        <ErrorBox message={error} />

        {tab === "ingest" && (
          <section className="card">
            <h2 className="cardTitle">New classification run</h2>
            <div className="row">
              <input
                type="file"
                accept="image/*"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              <button className="primaryBtn" onClick={submitIngest} disabled={apiBusy}>
                {apiBusy ? "Running pipeline…" : "Run OCR · classify · save"}
              </button>
            </div>

            {ingestResult && (
              <div className="grid2">
                <div>
                  <h3 className="sectionTitle">Document classification</h3>
                  <ClassificationCard classification={ingestResult.classification} />
                  <h3 className="sectionTitle">Structured extraction</h3>
                  <StructuredFieldsPanel fields={ingestResult.financial?.structured_fields || {}} />
                </div>
                <div>
                  <h3 className="sectionTitle">Progressive stages &amp; context signals</h3>
                  <div className="pillRow">
                    <span className="pill">Machine stage: {ingestResult.financial?.machine_pl_stage}</span>
                    <span className="pill">P&amp;L stage: {ingestResult.financial?.invoice_record?.pl_stage}</span>
                  </div>
                  <ContextSignalsPanel signals={ingestResult.financial?.context_signals || []} />
                  <h3 className="sectionTitle">Reviewer hints</h3>
                  <ul className="list">
                    {(ingestResult.financial?.invoice_record ? ingestResult.financial?.suggestions || [] : ingestResult.suggestions || []).map(
                      (s, i) => <li key={i}>{s}</li>
                    )}
                  </ul>
                </div>
              </div>
            )}
          </section>
        )}

        {tab === "ledger" && (
          <section className="card">
            <h2 className="cardTitle">Classified documents</h2>
            <div className="filters">
              <label>
                Tag
                <input
                  value={tagFilter}
                  onChange={(e) => setTagFilter(e.target.value)}
                  placeholder="e.g. reviewed"
                />
              </label>
              <label>
                From
                <input value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} placeholder="YYYY-MM-DD" />
              </label>
              <label>
                To
                <input value={dateTo} onChange={(e) => setDateTo(e.target.value)} placeholder="YYYY-MM-DD" />
              </label>
              <button className="secondaryBtn" onClick={refreshLedger} disabled={apiBusy}>
                Refresh
              </button>
            </div>

            <div className="grid2">
              <div className="tableWrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Processed</th>
                      <th>P&L Stage</th>
                      <th>Tags</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoices.map((inv) => (
                      <tr
                        key={inv.id}
                        className={inv.id === selectedId ? "rowSelected" : ""}
                        onClick={() => onSelectInvoice(inv.id)}
                      >
                        <td className="mono">{inv.id}</td>
                        <td>{inv.ingested_at?.slice(0, 19) || ""}</td>
                        <td>{inv.pl_stage}</td>
                        <td>{(inv.user_tags || []).join(", ")}</td>
                      </tr>
                    ))}
                    {!apiBusy && invoices.length === 0 && (
                      <tr>
                        <td colSpan="4" className="muted">
                          No documents yet — run a classification from “Classify &amp; ingest”.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              <div>
                <h3 className="sectionTitle">Selected document</h3>
                {selected ? (
                  <>
                    <div className="kv">
                      <div><strong>ID</strong></div>
                      <div className="mono">{selected.id}</div>
                      <div><strong>Stored image</strong></div>
                      <div className="muted">
                        {selected.source_path?.includes("ledger/images")
                          ? "Saved under data/ledger/images (reference below)"
                          : "Not available (ingested before image storage or without persist)"}
                      </div>
                    </div>

                    {invoiceImageUrl ? (
                      <div className="invoiceImageWrap">
                        <img
                          className="invoiceImage"
                          src={invoiceImageUrl}
                          alt="Scanned logistics document"
                        />
                      </div>
                    ) : (
                      <p className="muted smallNote">No stored scan for this record.</p>
                    )}

                    <h3 className="sectionTitle">Document classification</h3>
                    <ClassificationCard classification={selected.classification} />

                    <h3 className="sectionTitle">Structured extraction</h3>
                    <StructuredFieldsPanel fields={selected.structured_fields || {}} />

                    <AmountsExtractedPanel amounts={selected.amounts_extracted} />

                    <h3 className="sectionTitle">Context signals (machine)</h3>
                    <ContextSignalsPanel signals={selected.context_signals || []} />

                    <label className="fieldLabel">
                      Tags (comma separated)
                      <input value={patchTags} onChange={(e) => setPatchTags(e.target.value)} />
                    </label>
                    <label className="fieldLabel">
                      Notes
                      <textarea value={patchNotes} onChange={(e) => setPatchNotes(e.target.value)} rows={4} />
                    </label>
                    <label className="fieldLabel">
                      P&L stage override
                      <select value={patchStage} onChange={(e) => setPatchStage(e.target.value)}>
                        <option value="">(use stored)</option>
                        {STAGE_OPTIONS.map((s) => (
                          <option value={s} key={s}>
                            {s}
                          </option>
                        ))}
                      </select>
                    </label>

                    <button className="primaryBtn" onClick={submitPatch} disabled={apiBusy || !selectedId}>
                      Save tags/notes
                    </button>

                    {governance && (
                      <details className="govPanel" open>
                        <summary className="govSummary">Governance &amp; audit report</summary>
                        <p className="govNarrative">{governance.summary_paragraph}</p>
                        <h4 className="govSubhead">Reviewer checklist</h4>
                        <ul className="list govList">
                          {(governance.reviewer_checklist || []).map((line, i) => (
                            <li key={i}>{line}</li>
                          ))}
                        </ul>
                        <h4 className="govSubhead">Audit timeline</h4>
                        <AuditTimelinePanel items={governance.audit_timeline || []} />
                      </details>
                    )}
                  </>
                ) : (
                  <div className="muted">Select a document from the table.</div>
                )}
              </div>
            </div>
          </section>
        )}

        {tab === "pnl" && (
          <section className="card">
            <h2 className="cardTitle">Financial rollups (monthly)</h2>

            <div className="filters">
              <label>
                From
                <input value={pnlFrom} onChange={(e) => setPnlFrom(e.target.value)} placeholder="YYYY-MM-DD" />
              </label>
              <label>
                To
                <input value={pnlTo} onChange={(e) => setPnlTo(e.target.value)} placeholder="YYYY-MM-DD" />
              </label>
              <label>
                Currency
                <input value={rollupCurrency} onChange={(e) => setRollupCurrency(e.target.value)} placeholder="USD" />
              </label>
              <button className="secondaryBtn" onClick={() => runRollup()} disabled={apiBusy}>
                {apiBusy ? "Rolling up..." : "Recompute Rollup"}
              </button>
              <button className="secondaryBtn" onClick={refreshSnapshots} disabled={apiBusy}>
                Refresh
              </button>
            </div>

            <div className="row">
              <button
                className="secondaryBtn"
                onClick={() => {
                  const qs = new URLSearchParams();
                  if (pnlFrom.trim()) qs.set("from", pnlFrom.trim());
                  if (pnlTo.trim()) qs.set("to", pnlTo.trim());
                  const path = `/exports/pl.csv${qs.toString() ? `?${qs.toString()}` : ""}`;
                  downloadUrl(path, "pl_history.csv");
                }}
                disabled={apiBusy}
              >
                Export P&L CSV
              </button>
              <button
                className="secondaryBtn"
                onClick={() => {
                  const qs = new URLSearchParams();
                  if (tagFilter.trim()) qs.set("tag", tagFilter.trim());
                  if (pnlFrom.trim()) qs.set("from", pnlFrom.trim());
                  if (pnlTo.trim()) qs.set("to", pnlTo.trim());
                  const path = `/exports/invoices.csv${qs.toString() ? `?${qs.toString()}` : ""}`;
                  downloadUrl(path, "invoices.csv");
                }}
                disabled={apiBusy}
              >
                Export documents CSV
              </button>
            </div>

            <div className="tableWrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Period</th>
                    <th>Bucket</th>
                    <th>Total</th>
                    <th>Currency</th>
                  </tr>
                </thead>
                <tbody>
                  {snapshots.map((s) => (
                    <tr key={`${s.period_start}-${s.bucket}-${s.currency}`}>
                      <td>{s.period_start} → {s.period_end}</td>
                      <td>{s.bucket}</td>
                      <td className="mono">{Number(s.total).toFixed(2)}</td>
                      <td>{s.currency}</td>
                    </tr>
                  ))}
                  {!apiBusy && snapshots.length === 0 && (
                    <tr>
                      <td colSpan="4" className="muted">
                        No snapshots yet. Click “Recompute Rollup”.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

