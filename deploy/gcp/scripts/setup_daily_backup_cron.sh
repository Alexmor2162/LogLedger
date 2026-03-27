#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/ipd-prototype}"
CRON_EXPR="${CRON_EXPR:-30 2 * * *}" # daily 02:30

LINE="${CRON_EXPR} ${APP_DIR}/deploy/gcp/scripts/backup_ledger.sh >> ${APP_DIR}/backups/backup.log 2>&1"
( crontab -l 2>/dev/null | grep -v "backup_ledger.sh"; echo "$LINE" ) | crontab -

echo "Installed cron job: $LINE"
