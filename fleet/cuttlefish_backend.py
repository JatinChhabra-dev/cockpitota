"""
Cuttlefish Backend — launches and manages AAOS Cuttlefish instances on GCP Ubuntu Linux.
Implements the exact same interface as fleet/avd_backend.py so Fleet Manager, M2, M3, M4,
M5, M6, and M7 work identically in cloud phase (Spec §2.2 "Swappable at the edges").

Activate by setting in .env or environment:
    FLEET_BACKEND=cuttlefish
    CUTTLEFISH_HOME=/opt/cora/cuttlefish
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import time
from typing import Dict, Optional, Tuple

logger = logging.getLogger("fleet.cuttlefish")

CVD_HOME = os.environ.get("CUTTLEFISH_HOME", "/opt/cora/cuttlefish")

# Track allocated Cuttlefish instance numbers (1 -> port 6520, 2 -> 6521, 3 -> 6522 ...)
_allocated_nums: set[int] = set()


def _adb_path() -> str:
    """Returns Linux system adb binary path."""
    found = shutil.which("adb")
    if found:
        return found
    for candidate in ("/usr/bin/adb", "/opt/android/sdk/platform-tools/adb"):
        if os.path.isfile(candidate):
            return candidate
    return "adb"


def _run_adb(args: list[str], serial: Optional[str] = None, check: bool = False) -> subprocess.CompletedProcess:
    cmd = [_adb_path()]
    if serial:
        cmd += ["-s", serial]
    cmd += args
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=check)


def next_port() -> int:
    """Allocates next Cuttlefish ADB TCP port (6520, 6521, 6522, ...)."""
    for n in range(1, 32):
        if n not in _allocated_nums:
            _allocated_nums.add(n)
            return 6519 + n
    raise RuntimeError("No free Cuttlefish instance slots available (max 31)")


def _wait_for_boot(serial: str, timeout: int = 240) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        _run_adb(["connect", serial])
        res = _run_adb(["shell", "getprop", "sys.boot_completed"], serial=serial)
        if res.stdout.strip() == "1":
            return True
        time.sleep(3)
    return False


def _apply_locale(serial: str, locale: str):
    _run_adb(["root"], serial=serial)
    time.sleep(1)
    _run_adb(["connect", serial])
    _run_adb(["shell", "setprop", "persist.sys.locale", locale], serial=serial)
    _run_adb(["shell", "setprop", "debug.cora.locale", locale], serial=serial)
    _run_adb(["shell", "settings", "put", "system", "system_locales", locale], serial=serial)


def _apply_feature_flags(serial: str, flags: Dict[str, str]):
    for key, val in flags.items():
        prop = f"debug.cora.{key.lower()}"
        _run_adb(["shell", "setprop", prop, str(val)], serial=serial)


def launch_avd(
    avd_name: str,
    adb_port: int,
    locale: str = "en-US",
    feature_flags: Optional[Dict[str, str]] = None,
    display: Optional[Dict] = None,
) -> Tuple[int, str, float]:
    """
    Launches a Cuttlefish AAOS instance with the exact variant display geometry and WebRTC enabled.
    Returns (instance_num, adb_serial, boot_time_seconds).
    """
    t0 = time.time()
    inst_num = max(1, adb_port - 6519)
    serial = f"127.0.0.1:{adb_port}"

    # Adopt if already running & healthy
    if is_device_alive(serial):
        logger.info("Adopting already-online Cuttlefish instance %s", serial)
        _apply_locale(serial, locale)
        if feature_flags:
            _apply_feature_flags(serial, feature_flags)
        return inst_num, serial, round(time.time() - t0, 1)

    w = int((display or {}).get("width", 1920))
    h = int((display or {}).get("height", 1080))
    dpi = int((display or {}).get("density", 160))

    cvd_cli = shutil.which("cvd") or "/usr/bin/cvd"
    if not os.path.isfile(cvd_cli):
        raise FileNotFoundError(
            f"Cuttlefish cvd CLI not found at {cvd_cli}. "
            "Verify cuttlefish-user package installation."
        )

    # Each independent Cuttlefish group requires its own HOME dir + --group_name,
    # while sharing --host_path and --product_path from CVD_HOME.
    group_name = f"cora_{inst_num}"
    inst_home = os.path.join(CVD_HOME, "homes", f"cvd-{inst_num}")
    os.makedirs(inst_home, exist_ok=True)
    env = {**os.environ, "HOME": inst_home, "CUTTLEFISH_INSTANCE": str(inst_num)}

    # Clean any stale group registration for this slot before creating
    subprocess.run(
        [cvd_cli, "rm", f"--group_name={group_name}"],
        cwd=CVD_HOME,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    cmd = [
        cvd_cli,
        "create",
        f"--group_name={group_name}",
        f"--host_path={CVD_HOME}",
        f"--product_path={CVD_HOME}",
        f"--base_instance_num={inst_num}",
        "--daemon",
        "--enable_sandbox=false",
        "--gpu_mode=guest_swiftshader",
        f"--display0=width={w},height={h},dpi={dpi}",
        "--start_webrtc=true",
        f"--webrtc_device_id=cvd-{inst_num}",
        "--report_anonymous_usage_stats=n",
    ]
    logger.info("Launching Cuttlefish %s (group=%s, inst=%d, %dx%d@%d, serial=%s)...", avd_name, group_name, inst_num, w, h, dpi, serial)
    res = subprocess.run(cmd, cwd=CVD_HOME, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        _allocated_nums.discard(inst_num)
        raise RuntimeError(f"cvd create failed (rc={res.returncode}): {res.stderr.strip() or res.stdout.strip()}")

    if not _wait_for_boot(serial, timeout=240):
        stop_avd(serial, inst_num)
        raise RuntimeError(f"Cuttlefish {serial} did not complete boot within 240s")

    _apply_locale(serial, locale)
    if feature_flags:
        _apply_feature_flags(serial, feature_flags)
    # Stop native Cuttlefish rainbow EVS daemon immediately after boot
    for native_svc in ("evs_app", "evsmanagerd"):
        _run_adb(["shell", "stop", native_svc], serial=serial)
    _run_adb(["shell", "pkill", "-f", "evs_app"], serial=serial)

    boot_secs = round(time.time() - t0, 1)
    logger.info("Cuttlefish %s ONLINE in %.1fs (serial=%s)", avd_name, boot_secs, serial)
    return inst_num, serial, boot_secs


def stop_avd(serial: str, pid: Optional[int] = None):
    """Stops and removes the Cuttlefish group cleanly via `cvd rm` and releases its slot."""
    try:
        inst_num = pid if (pid and pid > 0) else (int(serial.split(":")[-1]) - 6519)
    except Exception:
        inst_num = 1

    group_name = f"cora_{inst_num}"
    cvd_cli = shutil.which("cvd") or "/usr/bin/cvd"
    inst_home = os.path.join(CVD_HOME, "homes", f"cvd-{inst_num}")
    env = {**os.environ, "HOME": inst_home, "CUTTLEFISH_INSTANCE": str(inst_num)}

    if os.path.isfile(cvd_cli):
        subprocess.run(
            [cvd_cli, "rm", f"--group_name={group_name}"],
            cwd=CVD_HOME,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    _run_adb(["disconnect", serial])
    _allocated_nums.discard(inst_num)
    logger.info("Stopped Cuttlefish group %s (%s)", group_name, serial)


def is_device_alive(serial: str) -> bool:
    if not serial:
        return False
    try:
        res = _run_adb(["devices"])
        return bool(re.search(rf"^{re.escape(serial)}\s+device\b", res.stdout, re.MULTILINE))
    except Exception:
        return False


def _get_installed_version(serial: str, package_name: str) -> Optional[str]:
    try:
        res = _run_adb(["shell", "dumpsys", "package", package_name], serial=serial)
        m = re.search(r"versionName=([^\s]+)", res.stdout)
        return m.group(1).strip() if m else None
    except Exception:
        return None


def ensure_demo_apps(serial: str, build_tag: str = "v1.0") -> dict[str, str]:
    """Conditional installer + auto-launcher for APP-1 & APP-2 on Cuttlefish."""
    build_map = {
        "v1.0": ("aurelia-ev-v1.0.apk", "1.0.0"),
        "v1.1": ("aurelia-ev-v1.1.apk", "1.1.0"),
        "v1.1-fix": ("aurelia-ev-v1.1-fix.apk", "1.1.1-fix"),
    }
    ev_apk_name, expected_ev_ver = build_map.get(build_tag, ("aurelia-ev-v1.0.apk", "1.0.0"))
    dist_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "dist"))
    status_info: dict[str, str] = {}

    # Disable Cuttlefish's built-in native rainbow EVS daemon (evs_app) & sample camera apps
    _run_adb(["root"], serial=serial)
    time.sleep(0.5)
    _run_adb(["connect", serial])
    for native_svc in ("evs_app", "evsmanagerd"):
        _run_adb(["shell", "stop", native_svc], serial=serial)
    _run_adb(["shell", "pkill", "-f", "evs_app"], serial=serial)
    for sample_pkg in (
        "com.google.android.car.samplerearviewservice",
        "com.google.android.car.evs",
        "com.google.android.car.evs.multi",
    ):
        _run_adb(["shell", "pm", "disable", sample_pkg], serial=serial)
        _run_adb(["shell", "pm", "disable-user", "--user", "0", sample_pkg], serial=serial)
        _run_adb(["shell", "pm", "disable-user", "--user", "10", sample_pkg], serial=serial)
        _run_adb(["shell", "am", "force-stop", sample_pkg], serial=serial)

    rv_apk = os.path.join(dist_dir, "aurelia-rearview-v1.0.apk")
    rv_ver = _get_installed_version(serial, "com.aurelia.rearview")
    if not rv_ver and os.path.isfile(rv_apk):
        _run_adb(["install", "-r", "-d", "-g", rv_apk], serial=serial)
        rv_ver = _get_installed_version(serial, "com.aurelia.rearview") or "1.0.0"
    status_info["com.aurelia.rearview"] = rv_ver or "missing"

    ev_apk = os.path.join(dist_dir, ev_apk_name)
    ev_ver = _get_installed_version(serial, "com.aurelia.ev")
    if ev_ver != expected_ev_ver and os.path.isfile(ev_apk):
        _run_adb(["install", "-r", "-d", "-g", ev_apk], serial=serial)
        ev_ver = _get_installed_version(serial, "com.aurelia.ev") or expected_ev_ver
    status_info["com.aurelia.ev"] = ev_ver or "missing"

    if ev_ver:
        _run_adb(["shell", "am", "start", "-n", "com.aurelia.ev/.MainActivity"], serial=serial)

    return status_info


def read_properties(serial: str, prop_names: list[str]) -> dict[str, str]:
    results = {}
    for prop in prop_names:
        res = _run_adb(["shell", "getprop", prop], serial=serial)
        results[prop] = res.stdout.strip()
    return results
