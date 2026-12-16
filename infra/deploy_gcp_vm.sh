#!/usr/bin/env bash
# CORA GCP Ubuntu 22.04 (n2-standard-16 Nested Virt) One-Shot Bootstrap Script
# Usage: sudo bash infra/deploy_gcp_vm.sh

set -euo pipefail

APP_DIR="/opt/cora/cockpit-ota"

echo "=== [1/6] Verifying Hardware Nested Virtualization (KVM) ==="
VMX_COUNT=$(grep -cw vmx /proc/cpuinfo || true)
if [ "$VMX_COUNT" -lt 1 ]; then
  echo "ERROR: Nested virtualization (vmx) not enabled on this VM!"
  echo "Recreate the VM using the ubuntu-2204-nested-virt image (see docs/DEPLOYMENT_GUIDE.md)."
  exit 1
fi
echo "  OK: $VMX_COUNT vCPUs with KVM/vmx enabled."

echo "=== [2/6] Installing System Packages (Python, Node, Docker, Nginx, ADB, KVM) ==="
apt-get update
apt-get install -y \
  git curl unzip nginx apache2-utils certbot python3-certbot-nginx \
  python3-pip python3-venv docker.io docker-compose-v2 \
  android-tools-adb qemu-kvm libvirt-daemon-system

# Install Node.js 20 LTS if missing
if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi

echo "=== [3/6] Setting up Python Virtual Environment ==="
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "=== [4/6] Building React Operations Console Production Bundle ==="
cd "$APP_DIR/console"
npm install
npm run build

echo "=== [5/6] Starting Eclipse hawkBit 1.0 Container (:8080) ==="
docker rm -f cora-hawkbit >/dev/null 2>&1 || true
docker run -d --name cora-hawkbit --restart unless-stopped -p 8080:8080 hawkbit/hawkbit-update-server:latest

echo "=== [6/6] Installing systemd Service & Nginx Reverse Proxy ==="
cp "$APP_DIR/infra/cora-api.service" /etc/systemd/system/cora-api.service
systemctl daemon-reload
systemctl enable --now cora-api

cp "$APP_DIR/infra/nginx-cora.conf" /etc/nginx/sites-available/cora
ln -sf /etc/nginx/sites-available/cora /etc/nginx/sites-enabled/cora
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo ""
echo "=== CORA CLOUD DEPLOYMENT COMPLETE ==="
echo "  1. Edit $APP_DIR/.env (set GEMINI_API_KEY, FLEET_BACKEND=cuttlefish, WEBRTC_PUBLIC_HOST=<VM_IP>)"
echo "  2. Restart backend: sudo systemctl restart cora-api"
echo "  3. Open http://<VM_EXTERNAL_IP> (CORA Console) and http://<VM_EXTERNAL_IP>:8080 (hawkBit admin/admin)"
