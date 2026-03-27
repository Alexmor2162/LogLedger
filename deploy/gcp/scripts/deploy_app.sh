#!/usr/bin/env bash
set -euo pipefail

# Build backend venv + frontend bundle for production on VM.
# Run inside app directory (default: /opt/ipd-prototype).

APP_DIR="${APP_DIR:-/opt/ipd-prototype}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
VENV_DIR="${VENV_DIR:-${APP_DIR}/.venv}"

cd "${APP_DIR}"

${PYTHON_BIN} -m venv "${VENV_DIR}"
source "${VENV_DIR}/bin/activate"
pip install --upgrade pip
pip install -r requirements.txt

npm run install-frontend

# Build frontend for same-origin API behind nginx
VITE_API_BASE_URL="/api" npm run build --prefix frontend/react

# Deploy static assets where nginx serves from
sudo mkdir -p /var/www/ipd-frontend
sudo rsync -a --delete frontend/react/dist/ /var/www/ipd-frontend/

cat <<MSG
App build complete.
- Python venv: ${VENV_DIR}
- Frontend static files: /var/www/ipd-frontend
Next: install systemd unit + nginx site, then restart services.
MSG
