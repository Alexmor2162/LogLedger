#!/usr/bin/env bash
set -euo pipefail

# Adds swap file to reduce OOM risk on tiny VMs.
SWAP_SIZE_GB="${SWAP_SIZE_GB:-2}"
SWAP_FILE="/swapfile"

if sudo swapon --show | grep -q "${SWAP_FILE}"; then
  echo "Swap already enabled at ${SWAP_FILE}"
  exit 0
fi

sudo fallocate -l "${SWAP_SIZE_GB}G" "${SWAP_FILE}" || sudo dd if=/dev/zero of="${SWAP_FILE}" bs=1M count=$((SWAP_SIZE_GB*1024))
sudo chmod 600 "${SWAP_FILE}"
sudo mkswap "${SWAP_FILE}"
sudo swapon "${SWAP_FILE}"

if ! grep -q "${SWAP_FILE}" /etc/fstab; then
  echo "${SWAP_FILE} none swap sw 0 0" | sudo tee -a /etc/fstab >/dev/null
fi

echo "Swap enabled (${SWAP_SIZE_GB}G)."
