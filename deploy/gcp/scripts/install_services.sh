#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/ipd-prototype}"

sudo cp "${APP_DIR}/deploy/gcp/systemd/ipd-api.service" /etc/systemd/system/ipd-api.service
sudo systemctl daemon-reload
sudo systemctl enable ipd-api
sudo systemctl restart ipd-api

sudo cp "${APP_DIR}/deploy/gcp/nginx/ipd.conf" /etc/nginx/sites-available/ipd.conf
sudo ln -sf /etc/nginx/sites-available/ipd.conf /etc/nginx/sites-enabled/ipd.conf
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo "Services installed and restarted: ipd-api + nginx"
