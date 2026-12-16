# CORA — Stakeholder Demo & Cloud Deployment Guide

> **Compliance Notice:** *Evidence prepared for SUMS review. Not a type-approval or certification decision.*  
> Fictional OEM: **Aurelia Motors** · Reference Architecture: **Ferfier CORA POC Build Spec §3**

This guide covers **every practical deployment option** for running a full, real stakeholder demo of **CORA** (all 7 modules: M1 Virtual AAOS Fleet, M2 VHAL Signal Simulator, M3 Kotlin OEM Apps, M4 Eclipse hawkBit OTA, M5 Equivalence Engine & Gate, M6 Gemini AI Layer, M7 UNECE R156 Dossier), along with **realistic cost comparisons** and **step-by-step deployment commands**.

---

## 1. Key Technical Constraint to Understand First

Running **3 parallel Android Automotive OS (AAOS) cockpits** (`VAR-A`, `VAR-B`, `VAR-C`) requires **hardware virtualization (KVM / Nested Virtualization)** and **≥ 24–32 GB RAM**:
* Standard serverless platforms (**Vercel, Netlify, Cloud Run, AWS Lambda**) can host the React Console (`console/`) and FastAPI backend, **but cannot run AAOS emulators / Cuttlefish**.
* Among hyperscalers, **Google Cloud Platform (GCP)** is strongly recommended (matching Spec §3) because GCP supports **nested virtualization on standard `n2-standard-16` VMs (~$0.78/hr)**, whereas AWS requires bare-metal `.metal` instances (~$3.00–$4.60/hr).

---

## 2. All Deployment Options & Cost Comparison

| Option | Architecture | Setup Time | Always-On Monthly Cost | On-Demand / Demo-Only Cost *(20–40 hrs/mo)* | Best For |
|---|---|---|---|---|---|
| **Option 1: Local Host + Cloudflare Tunnel** | Your 32 GB Windows laptop runs AAOS AVDs + FastAPI + React + Docker hawkBit; exposed via HTTPS URL | **5 mins** | **$0 / mo** | **$0 / mo** | **Immediate live stakeholder demo** (zero cloud setup, 100% real emulators) |
| **Option 2: Single GCP Nested-Virt VM** *(Recommended Cloud POC)* | 1 × GCP `n2-standard-16` (16 vCPU, 64 GB RAM, 200 GB SSD, Ubuntu 22.04 + KVM) running Cuttlefish + Docker hawkBit + FastAPI + Nginx React UI | **30–45 mins** | **~$590 / mo** | **~$35 – $55 / mo** *(with auto-stop)* | **Dedicated cloud demo URL** for remote stakeholders & customer teams |
| **Option 3: Full Spec §3 GCP Enterprise POC** | GKE Autopilot (Control Plane + hawkBit + Console) + 2 × `n2-standard-16` Cuttlefish Warm Pool + Cloud SQL Postgres 16 + GCS + IAP + KMS | **1–2 days** | **~$1,450 / mo** | **~$380 – $550 / mo** *(warm pool scheduled)* | **Multi-team / multi-customer production POC** with IAP SSO & HA |
| **Option 4: Azure Nested-Virt VM** | 1 × `Standard_D16s_v5` (16 vCPU, 64 GB RAM, 256 GB Premium SSD, Ubuntu 22.04 + KVM) | **45 mins** | **~$585 / mo** | **~$40 – $60 / mo** *(with auto-stop)* | Customers standardized on **Microsoft Azure** |
| **Option 5: AWS Bare Metal EC2** | 1 × `c6i.metal` / `m6i.metal` (nested virt requires `.metal` on AWS) | **45–60 mins** | **~$2,500+ / mo** | **~$120 – $220 / mo** *(strict stop/start)* | Customers strictly mandated on **AWS** |

### Cost Breakdown Details (Option 2 — Recommended GCP Cloud POC)
| Component | Specification | Unit Rate (`us-central1` / `asia-south1`) | Demo-Only Est. *(30 hrs/mo)* | Always-On Est. *(730 hrs/mo)* |
|---|---|---|---|---|
| **Compute VM** | `n2-standard-16` (16 vCPU, 64 GB RAM, KVM) | ~$0.78 / hr | ~$23.40 | ~$569.40 |
| **Boot + Image Disk** | 200 GB Balanced Persistent Disk (`pd-balanced`) | ~$0.10 / GB-mo | ~$20.00 | ~$20.00 |
| **Static IP + Egress** | 1 External IP + < 20 GB demo traffic | ~$3 / mo | ~$3.00 | ~$3.00 |
| **Gemini API (`M6`)** | `gemini-2.5-flash` (~10k tokens per full demo) | ~$0.01 / demo | **< $1.00** | **< $5.00** |
| **Total** | | | **~$47 / month** | **~$597 / month** |

> **Cost Guardrail Tip (Spec §3.1):** Enable a GCP **Instance Schedule** or a 30-minute idle auto-stop cron job on the VM. When stopped, you pay **only for the 200 GB disk (~$20/mo)** and **$0/hr for compute**!

---

## 3. Step-by-Step Guide — Option 1 (Fastest: $0 HTTPS Demo in 5 Minutes)

If your stakeholder demo is soon and you want to share a live public HTTPS link running on your 32 GB Windows machine:

### 1. Build the React Production Bundle
```powershell
cd "C:\Users\JatinChhabra\Desktop\Cockpit & OTA\cockpit-ota\console"
npm run build
```

### 2. Start All Local Services
* **Terminal 1 (Unified Backend API `:8001`)**:
  ```powershell
  cd "C:\Users\JatinChhabra\Desktop\Cockpit & OTA\cockpit-ota"
  python -m uvicorn fleet.manager:app --host 0.0.0.0 --port 8001
  ```
* **Terminal 2 (Console `:3000`)**:
  ```powershell
  cd "C:\Users\JatinChhabra\Desktop\Cockpit & OTA\cockpit-ota\console"
  npm run preview -- --host 0.0.0.0 --port 3000
  ```
* **Terminal 3 *(Optional — Live Eclipse hawkBit `:8080`)***:
  ```powershell
  docker start cora-hawkbit
  ```

### 3. Expose Securely Over HTTPS via Cloudflare Tunnel (Zero Port-Forwarding)
```powershell
# Install once: winget install Cloudflare.cloudflared
cloudflared tunnel --url http://localhost:3000
```
Cloudflare gives you an instant `https://<random>.trycloudflare.com` URL that proxies cleanly to your local CORA Console (which already proxies `/v1`, `/health`, and `/evidence` to `:8001`).
* **Screen-sharing tip**: During live stakeholder calls (Teams/Zoom/Meet), share your desktop showing the **CORA Console** on one half and the **live AAOS `VAR-A` & `VAR-B` emulator windows** on the other half so stakeholders watch the speedometer, UX lock, Rear-view `< 500 ms`, and `VAR-B` defect live!

---

## 4. Step-by-Step Guide — Option 2 (Dedicated Cloud Deployment on GCP)

Recommended when stakeholders need a permanent cloud URL (`https://cora-demo.yourcompany.com`) accessible from anywhere.

### Step 1 — Create the VM Using GCP Console UI (or `gcloud` CLI)

#### Using GCP Console UI (Click-by-Click)
1. **Enable Nested Virtualization** *(one-time via Cloud Shell icon `>_` at top-right of GCP Console — GCP Console UI doesn't expose the nested-virt license checkbox directly, so run this single command in Cloud Shell)*:
   ```bash
   gcloud compute images create ubuntu-2204-nested-virt \
     --source-image-family=ubuntu-2204-lts \
     --source-image-project=ubuntu-os-cloud \
     --licenses="https://www.googleapis.com/compute/v1/projects/vm-options/global/licenses/enable-vmx"
   ```
2. **Create VM in GCP Console**:
   * Go to **Compute Engine → VM instances → Create instance**.
   * **Name**: `cora-demo-host`
   * **Region / Zone**: `asia-south1 (Mumbai)` or `us-central1 (Iowa)`
   * **Machine configuration**: Series **`N2`** → Machine type **`n2-standard-16`** (16 vCPU, 64 GB memory).
   * **Boot disk → Change**: Click **Custom images** tab → select **`ubuntu-2204-nested-virt`** → Disk type **Balanced persistent disk** → Size **`200 GB`**.
   * **Firewall**: Check **Allow HTTP traffic** and **Allow HTTPS traffic**.
   * **Networking → Network tags**: Add `cora-web`.
   * Click **Create**.
3. **Open Port `8080` (Optional, for live hawkBit UI) & `8443` (Cuttlefish WebRTC)**:
   * Go to **VPC Network → Firewall → Create firewall rule**.
   * **Name**: `allow-cora-demo-ports`, **Targets**: Specified target tags → `cora-web`, **Source IPv4 ranges**: `0.0.0.0/0` (or your office IP), **TCP ports**: `8080,8443`. Click **Create**.
4. **Set Up Auto-Stop Schedule (Cost Guardrail)** in GCP Console:
   * Go to **Compute Engine → VM instances → Instance schedules → Create schedule**.
   * Set **Start time** (e.g. 15 mins before demos) and **Stop time** (e.g. 8:00 PM daily), then attach `cora-demo-host`.
5. **Set Up Budget Alert** in GCP Console:
   * Go to **Billing → Budgets & alerts → Create budget** → Target `$100` → Thresholds `50%`, `80%`, `100%`.

*(CLI alternative if you prefer running everything from terminal:)*
```bash
export PROJECT_ID="ferfier-cora-poc"
export ZONE="asia-south1-a"
gcloud config set project $PROJECT_ID

gcloud compute instances create cora-demo-host \
  --zone=$ZONE \
  --machine-type=n2-standard-16 \
  --image=ubuntu-2204-nested-virt \
  --boot-disk-size=200GB \
  --boot-disk-type=pd-balanced \
  --tags=cora-web,http-server,https-server
```

### Step 3 — SSH In & Verify KVM + Install Dependencies
```bash
gcloud compute ssh cora-demo-host --zone=$ZONE

# 1. Confirm hardware virtualization (must output >= 1)
grep -cw vmx /proc/cpuinfo

# 2. Install base packages, Docker, Python 3.12, Node 20, Nginx, ADB
sudo apt-get update && sudo apt-get install -y \
  git curl unzip nginx certbot python3-certbot-nginx \
  python3-pip python3-venv docker.io docker-compose-v2 \
  android-tools-adb qemu-kvm libvirt-daemon-system

sudo usermod -aG kvm,docker $USER
# Log out and back in once so kvm & docker group memberships apply
```

### Step 4 — Install AAOS Cuttlefish (Cloud Equivalent of Local AVDs)
```bash
# Install Cuttlefish host packages (official AOSP Debian packages)
git clone https://github.com/google/android-cuttlefish
cd android-cuttlefish
tools/buildutils/build_packages.sh
sudo dpkg -i ./cuttlefish-base_*.deb ./cuttlefish-user_*.deb || sudo apt-get install -f -y
sudo usermod -aG kvm,cvdnetwork,render $USER
```
Download an `aosp_cf_x86_64_auto` image + `cvd-host_package.tar.gz` from [ci.android.com](https://ci.android.com) into `/opt/cora/cuttlefish/`.
* Cuttlefish natively exposes **WebRTC live screens** on `https://<host>:8443` (fulfilling **M7-FR2** live embedded cockpit streaming in the console!).

### Step 5 — Deploy CORA Backend, hawkBit & React Console
```bash
# 1. Clone your pushed GitHub repo
git clone <YOUR_GITHUB_REPO_URL> /opt/cora/cockpit-ota
cd /opt/cora/cockpit-ota

# 2. Configure .env (never commit to Git)
cp .env.example .env
nano .env   # Paste your GEMINI_API_KEY

# 3. Install Python dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 4. Start Eclipse hawkBit 1.0 + Postgres 16
docker compose -f infra/docker-compose.yml up -d
# (Or standalone H2 hawkBit: docker run -d --name cora-hawkbit -p 8080:8080 hawkbit/hawkbit-update-server:latest)

# 5. Build React production bundle
cd console
npm install
npm run build
```

### Step 6 — Run Backend as a `systemd` Service + Nginx Reverse Proxy (HTTPS)
Create `/etc/systemd/system/cora-api.service`:
```ini
[Unit]
Description=CORA Unified FastAPI Backend
After=network.target docker.service

[Service]
WorkingDirectory=/opt/cora/cockpit-ota
ExecStart=/opt/cora/cockpit-ota/.venv/bin/python -m uvicorn fleet.manager:app --host 127.0.0.1 --port 8001
Restart=always
User=ubuntu

[Install]
WantedBy=multi-user.target
```
Enable & start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cora-api
```

Configure Nginx (`/etc/nginx/sites-available/cora`):
```nginx
server {
    listen 80;
    server_name cora-demo.yourcompany.com;

    root /opt/cora/cockpit-ota/console/dist;
    index index.html;

    # Protect stakeholder demo with Basic Auth (or put Google Cloud IAP in front)
    auth_basic "CORA Stakeholder Demo";
    auth_basic_user_file /etc/nginx/.htpasswd;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location ~ ^/(v1|health|evidence) {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 300s;
    }
}
```
Enable site & issue free Let's Encrypt HTTPS certificate:
```bash
sudo apt-get install -y apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd demo
sudo ln -s /etc/nginx/sites-available/cora /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d cora-demo.yourcompany.com
```

### Step 7 — Enable Cost Guardrails (Spec §3.1)
1. **Budget Alerts**: In GCP Console → **Billing → Budgets & alerts**, set a monthly budget (e.g., **$100**) with alerts at **50%, 80%, and 100%**.
2. **Auto-Stop Schedule**: In GCP Console → **Compute Engine → Instance schedules**, create a schedule to **start 15 minutes before demos** and **auto-stop at 8:00 PM daily** (saves ~85–90% of monthly compute cost!).

---

## 5. Exact Code Changes Required for Cuttlefish on GCP (Linux)

Because CORA follows **Spec §2.2 (*"Swappable at the edges"*)**, **90% of the codebase requires ZERO changes** when moving from local Windows AVDs to GCP Ubuntu Cuttlefish:

### Modules Requiring ZERO Changes
* **`signals/` (M2)**: Cuttlefish AAOS exposes the exact same AIDL VHAL service (`dumpsys android.hardware.automotive.vehicle.IVehicle/default --set`) over `adb -s 127.0.0.1:6520`.
* **`apps/dist/*.apk` (M3)**: Same signed Kotlin APKs (`aurelia-ev-v1.0/v1.1/v1.1-fix.apk`, `aurelia-rearview-v1.0.apk`) install cleanly via `adb install -r -d -g`.
* **`ota/` (M4), `engine/` (M5), `ai/` (M6), `dossier/` (M7)**: All read `inst.adb_serial` dynamically (`127.0.0.1:6520` works identically to `emulator-5554`).

### The 3 Small Code Changes Needed for Cuttlefish

#### Change 1 — Add `fleet/cuttlefish_backend.py` (Swap for `fleet/avd_backend.py`)
Cuttlefish differs from Android Studio AVDs in 3 ways:
1. **Launch command**: Uses `launch_cvd` with `--base_instance_num=<1|2|3>` and `--display0=width=...,height=...,dpi=160 --start_webrtc=true` instead of `emulator.exe -avd`.
2. **ADB serial & port**: Cuttlefish uses TCP serials **`127.0.0.1:6520`**, **`127.0.0.1:6521`**, **`127.0.0.1:6522`** (instead of `emulator-5554/5556/5558`).
3. **Stop command**: Uses `stop_cvd` (with `CUTTLEFISH_INSTANCE=<n>`) instead of `adb emu kill`.

Drop-in `fleet/cuttlefish_backend.py` skeleton (same function signatures as `avd_backend.py`):
```python
import os, re, shutil, subprocess, time
from fleet.avd_backend import ensure_demo_apps, read_properties  # reuse directly!

CVD_HOME = os.environ.get("CUTTLEFISH_HOME", "/opt/cora/cuttlefish")
_allocated_nums: set[int] = set()

def _adb_path() -> str:
    return shutil.which("adb") or "/usr/bin/adb"

def next_port() -> int:
    # Returns Cuttlefish ADB TCP port: 6520, 6521, 6522 ...
    for n in range(1, 16):
        if n not in _allocated_nums:
            _allocated_nums.add(n)
            return 6519 + n
    raise RuntimeError("No free Cuttlefish instance slots")

def launch_avd(avd_name: str, adb_port: int, locale: str = "en-US", feature_flags: dict | None = None, display: dict | None = None):
    t0 = time.time()
    inst_num = adb_port - 6519  # 1, 2, 3 ...
    serial = f"127.0.0.1:{adb_port}"
    w = (display or {}).get("width", 1920)
    h = (display or {}).get("height", 1080)
    dpi = (display or {}).get("density", 160)

    env = {**os.environ, "HOME": f"{CVD_HOME}/instances/cvd-{inst_num}"}
    os.makedirs(env["HOME"], exist_ok=True)
    subprocess.run([
        f"{CVD_HOME}/bin/launch_cvd",
        f"--base_instance_num={inst_num}",
        "--daemon",
        f"--display0=width={w},height={h},dpi={dpi}",
        "--start_webrtc=true",
        f"--webrtc_device_id=cvd-{inst_num}",
    ], cwd=CVD_HOME, env=env, check=True)

    # Connect ADB over TCP & wait for boot_completed=1
    subprocess.run([_adb_path(), "connect", serial], check=False)
    # Apply persist.sys.locale & debug.cora.* feature flags via adb root (same as avd_backend.py)
    return inst_num, serial, round(time.time() - t0, 1)

def stop_avd(serial: str, pid: int | None = None):
    inst_num = pid or (int(serial.split(":")[-1]) - 6519)
    env = {**os.environ, "HOME": f"{CVD_HOME}/instances/cvd-{inst_num}"}
    subprocess.run([f"{CVD_HOME}/bin/stop_cvd"], cwd=CVD_HOME, env=env, check=False)
    _allocated_nums.discard(inst_num)

def is_device_alive(serial: str) -> bool:
    res = subprocess.run([_adb_path(), "devices"], capture_output=True, text=True)
    return bool(re.search(rf"^{re.escape(serial)}\s+device\b", res.stdout, re.MULTILINE))
```

#### Change 2 — Select Backend via Environment Variable in `fleet/manager.py`
In `fleet/manager.py` (line 31 & line 76):
1. Switch import based on `FLEET_BACKEND` env var:
   ```python
   if os.environ.get("FLEET_BACKEND", "avd").lower() == "cuttlefish":
       import fleet.cuttlefish_backend as avd
   else:
       import fleet.avd_backend as avd
   ```
2. In `_get_injector(serial)`, use `adb_path = avd._adb_path()` instead of joining `sdk_root/platform-tools/adb` (so Linux uses `/usr/bin/adb` directly without needing a full Android SDK installed!).

#### Change 3 — Live WebRTC Stream URL in `fleet/stream.py` *(Optional — for Embedded Live Screens)*
In `fleet/stream.py` (`get_stream_url`):
* When `FLEET_BACKEND=cuttlefish`, return `https://<YOUR_DOMAIN>:8443/devices/cvd-{inst_num}/files/client.html` (or proxy `/webrtc/` through Nginx) so `FleetTab.tsx` can display live interactive cockpit screens right inside the browser (fulfilling **M7-FR2**).

---

## 6. Pre-Demo Stakeholder Readiness Checklist (Spec §11 & §14)

- [ ] **Clean Evidence Reset**: Clear `evidence/runs/`, `evidence/gates/`, `evidence/dossiers/`, `evidence/ai_records.json`, `evidence/ota_ledger.json` before starting.
- [ ] **Gemini API Key Verified**: Check `AI Review (M6)` header shows `gemini / gemini-2.5-flash`.
- [ ] **Mandatory Disclaimer Visible**: Confirm *"Evidence prepared for SUMS review. Not a type-approval or certification decision."* appears in the top header and exported R156 HTML/PDF dossiers.
- [ ] **Warm Fleet Ready**: Boot `VAR-A` and `VAR-B` 2 minutes before stakeholders join so cold-boot wait doesn't eat into presentation time.
- [ ] **Fallback Recording**: Per Spec §11, keep a 5-minute screen recording of one clean end-to-end 9-beat pass as backup in case of Wi-Fi drops.
