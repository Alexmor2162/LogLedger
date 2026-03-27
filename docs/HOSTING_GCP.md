# GCP hosting runbook (near-free)

This runbook implements the low-cost roadmap on a single Ubuntu VM (`e2-micro` first).

## 1) Provision VM
- Create Compute Engine VM in free-tier eligible region.
- Open firewall ports: `22`, `80`.
- Reserve a static external IP if you want stable access.

## 2) Bootstrap machine

SSH into VM, then run:

```bash
cd /opt
sudo git clone <your-repo-url> ipd-prototype
cd ipd-prototype
./deploy/gcp/scripts/bootstrap_vm.sh
```

## 3) Build app artifacts

```bash
cd /opt/ipd-prototype
./deploy/gcp/scripts/deploy_app.sh
```

This creates:
- Python venv: `/opt/ipd-prototype/.venv`
- Frontend static bundle: `/var/www/ipd-frontend`

## 4) Install backend + nginx services

```bash
cd /opt/ipd-prototype
./deploy/gcp/scripts/install_services.sh
```

Nginx listens on port 80 and proxies `/api/*` to FastAPI on `127.0.0.1:8000`.

## 5) Validate deployment

Without sample ingest:

```bash
BASE_URL=http://<VM_PUBLIC_IP> ./deploy/gcp/scripts/validate_deploy.sh
```

With sample image:

```bash
BASE_URL=http://<VM_PUBLIC_IP> SAMPLE_IMAGE=/path/to/sample.jpg ./deploy/gcp/scripts/validate_deploy.sh
```

## 6) Cost hardening (optional)

Enable swap (helps tiny VM avoid OOM on OCR spikes):

```bash
SWAP_SIZE_GB=2 ./deploy/gcp/scripts/enable_swap.sh
```

Manual/cron backup of ledger + images:

```bash
./deploy/gcp/scripts/backup_ledger.sh
```

Upload backup to Cloud Storage (optional):

```bash
GCS_URI=gs://<bucket>/ipd-backups ./deploy/gcp/scripts/backup_ledger.sh
```

## 7) API key production mode (optional)

Edit `/etc/systemd/system/ipd-api.service` and uncomment/set:

```ini
Environment=FINANCIAL_API_KEY=your_secret_key
```

Then reload service:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ipd-api
```

## Notes
- Frontend is built with `VITE_API_BASE_URL=/api` in `deploy_app.sh` for same-origin routing.
- If OCR/embedding load is too high on `e2-micro`, move to `e2-small`.

## 8) Optional hardening helpers

Enable API key protection for all non-health routes:

```bash
API_KEY=<strong_secret> ./deploy/gcp/scripts/enable_api_key.sh
```

Install daily backup cron:

```bash
./deploy/gcp/scripts/setup_daily_backup_cron.sh
```

You can override backup schedule with `CRON_EXPR`, for example:

```bash
CRON_EXPR="0 3 * * *" ./deploy/gcp/scripts/setup_daily_backup_cron.sh
```
