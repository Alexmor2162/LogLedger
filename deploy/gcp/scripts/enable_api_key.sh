#!/usr/bin/env bash
set -euo pipefail

# Usage: API_KEY=... ./deploy/gcp/scripts/enable_api_key.sh
API_KEY="${API_KEY:-}"
UNIT_PATH="/etc/systemd/system/ipd-api.service"

if [[ -z "${API_KEY}" ]]; then
  echo "Set API_KEY env var before running this script." >&2
  exit 1
fi

if [[ ! -f "${UNIT_PATH}" ]]; then
  echo "Service unit not found at ${UNIT_PATH}" >&2
  exit 1
fi

sudo sed -i.bak '/^# Environment=FINANCIAL_API_KEY=/d' "${UNIT_PATH}"
if grep -q '^Environment=FINANCIAL_API_KEY=' "${UNIT_PATH}"; then
  sudo sed -i.bak "s|^Environment=FINANCIAL_API_KEY=.*|Environment=FINANCIAL_API_KEY=${API_KEY}|" "${UNIT_PATH}"
else
  sudo sed -i.bak '/^Environment=LEDGER_DB_PATH=/a Environment=FINANCIAL_API_KEY='"${API_KEY}" "${UNIT_PATH}"
fi

sudo systemctl daemon-reload
sudo systemctl restart ipd-api

echo "API key enabled and ipd-api restarted."
