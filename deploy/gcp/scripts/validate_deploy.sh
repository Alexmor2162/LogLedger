#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1}"
API_KEY="${FINANCIAL_API_KEY:-}"
SAMPLE_IMAGE="${SAMPLE_IMAGE:-}"

curl_with_auth() {
  if [[ -n "${API_KEY}" ]]; then
    curl -fsS -H "X-API-Key: ${API_KEY}" "$@"
  else
    curl -fsS "$@"
  fi
}

API_PREFIX="${API_PREFIX:-}"

# If not explicitly set, auto-detect /api prefix.
if [[ -z "${API_PREFIX}" ]]; then
  if curl -fsS "${BASE_URL}/api/health" >/dev/null 2>&1; then
    API_PREFIX="/api"
  else
    API_PREFIX=""
  fi
fi

echo "[1/5] Health check"
curl_with_auth "${BASE_URL}${API_PREFIX}/health" >/dev/null
echo "  ok"

echo "[2/5] List invoices"
curl_with_auth "${BASE_URL}${API_PREFIX}/ledger/invoices" >/dev/null
echo "  ok"

if [[ -n "${SAMPLE_IMAGE}" && -f "${SAMPLE_IMAGE}" ]]; then
  echo "[3/5] Ingest sample image"
  INV_JSON=$(curl_with_auth "${BASE_URL}${API_PREFIX}/documents/ingest/upload?persist_ledger=true&return_embedding=false" -F "file=@${SAMPLE_IMAGE}")
  INV_ID=$(python3 - <<'PY'
import json,sys
obj=json.loads(sys.stdin.read())
print(((obj.get('financial') or {}).get('invoice_record') or {}).get('id',''))
PY
<<<"${INV_JSON}")
  if [[ -z "${INV_ID}" ]]; then
    echo "  failed to extract invoice id" >&2
    exit 1
  fi
  echo "  ingested invoice: ${INV_ID}"

  echo "[4/5] Governance endpoint"
  curl_with_auth "${BASE_URL}${API_PREFIX}/ledger/invoices/${INV_ID}/governance" >/dev/null
  echo "  ok"

  echo "[5/5] Image endpoint"
  curl_with_auth "${BASE_URL}${API_PREFIX}/ledger/invoices/${INV_ID}/image" >/dev/null
  echo "  ok"
else
  echo "[3-5/5] Skipped ingest/governance/image checks (set SAMPLE_IMAGE=/path/to/img)"
fi

echo "Validation complete."
