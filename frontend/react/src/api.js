export function getApiBaseUrl() {
  const u = import.meta.env.VITE_API_BASE_URL;
  if (u === "" || u === undefined || u === null) return "http://localhost:8000";
  return String(u);
}

const apiBaseUrl = getApiBaseUrl();

const apiKey = import.meta.env.VITE_API_KEY || "";

function authHeaders() {
  if (!apiKey) return {};
  return { "X-API-Key": apiKey };
}

export async function fetchJson(path, { method = "GET", body } = {}) {
  const res = await fetch(`${apiBaseUrl}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }

  return res.json();
}

/**
 * Fetch invoice image with API key header; returns a blob: URL (caller must revokeObjectURL).
 */
export async function fetchInvoiceImageObjectUrl(invoiceId) {
  const res = await fetch(`${apiBaseUrl}/ledger/invoices/${encodeURIComponent(invoiceId)}/image`, {
    method: "GET",
    headers: {
      ...authHeaders(),
    },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export async function ingestUpload(file, { persist_ledger = true } = {}) {
  const form = new FormData();
  form.append("file", file);

  const qs = new URLSearchParams({
    persist_ledger: persist_ledger ? "true" : "false",
    return_embedding: "false",
  }).toString();

  const res = await fetch(`${apiBaseUrl}/documents/ingest/upload?${qs}`, {
    method: "POST",
    headers: {
      ...authHeaders(),
    },
    body: form,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }

  return res.json();
}

export function downloadUrl(pathWithQuery, filename) {
  const url = `${apiBaseUrl}${pathWithQuery}`;
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  a.download = filename || "";
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

