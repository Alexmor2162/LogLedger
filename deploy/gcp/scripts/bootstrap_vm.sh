#!/usr/bin/env bash
set -euo pipefail

# Bootstrap an Ubuntu VM for low-cost IPD deployment.
# Run as a sudo-capable user on the VM.

APP_DIR="${APP_DIR:-/opt/ipd-prototype}"
APP_USER="${APP_USER:-ipd}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

sudo apt-get update -y
sudo apt-get install -y \
  git curl ca-certificates gnupg \
  nginx \
  tesseract-ocr \
  ${PYTHON_BIN} ${PYTHON_BIN}-venv ${PYTHON_BIN}-dev \
  build-essential

# Node.js 20.x (for building React assets)
if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

# Create dedicated app user + directory
if ! id -u "${APP_USER}" >/dev/null 2>&1; then
  sudo useradd -m -s /bin/bash "${APP_USER}"
fi
sudo mkdir -p "${APP_DIR}"
sudo chown -R "${APP_USER}:${APP_USER}" "${APP_DIR}"

# Enable base services
sudo systemctl enable nginx

cat <<MSG
Bootstrap complete.
Next steps:
1) Copy project into ${APP_DIR}
2) Run deploy/gcp/scripts/deploy_app.sh as ${APP_USER}
3) Install systemd + nginx configs from deploy/gcp/{systemd,nginx}
MSG
