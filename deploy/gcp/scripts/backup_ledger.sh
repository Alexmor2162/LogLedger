#!/usr/bin/env bash
set -euo pipefail

# Cheap backup: archive SQLite + images; optional upload to GCS.
APP_DIR="${APP_DIR:-/opt/ipd-prototype}"
BACKUP_DIR="${BACKUP_DIR:-${APP_DIR}/backups}"
LEDGER_DB="${LEDGER_DB:-${APP_DIR}/data/ledger/ledger.sqlite}"
LEDGER_IMAGES_DIR="${LEDGER_IMAGES_DIR:-${APP_DIR}/data/ledger/images}"
GCS_URI="${GCS_URI:-}" # e.g. gs://my-bucket/ipd-backups

mkdir -p "${BACKUP_DIR}"
TS="$(date +%Y%m%d_%H%M%S)"
ARCHIVE="${BACKUP_DIR}/ledger_backup_${TS}.tar.gz"

tar -czf "${ARCHIVE}" \
  -C "${APP_DIR}" \
  "${LEDGER_DB#${APP_DIR}/}" \
  "${LEDGER_IMAGES_DIR#${APP_DIR}/}" 2>/dev/null || {
  echo "Backup failed; verify LEDGER_DB / LEDGER_IMAGES_DIR paths" >&2
  exit 1
}

echo "Created backup: ${ARCHIVE}"

if [[ -n "${GCS_URI}" ]]; then
  if ! command -v gsutil >/dev/null 2>&1; then
    echo "gsutil not found; install google-cloud-cli to upload" >&2
    exit 1
  fi
  gsutil cp "${ARCHIVE}" "${GCS_URI}/"
  echo "Uploaded to ${GCS_URI}/"
fi
