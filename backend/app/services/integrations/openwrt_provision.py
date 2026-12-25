"""Safe, idempotent, SSH-based OpenWrt router provisioning service.

Supports two modes:
- ``dry_run`` (default): strictly read-only inspection returning current state,
  warnings, and the exact commands that would be executed.
- ``apply``: applies only the missing/out-of-date items using drop-in files
  (``/usr/share/rpcd/acl.d/iploom.json`` and ``/etc/sysctl.d/99-iploom.conf``)
  with atomic writes, JSON validation, backup/rollback, and post-apply checks.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import paramiko

from app.routers.ssh import (
    _HostKeyVerificationRequired,
    _TOFUHostKeyPolicy,
    _host_key_entry,
    _key_fingerprint,
    _known_hosts_lock,
    _known_hosts_path,
    _resolve_credentials,
)

logger = logging.getLogger(__name__)

ACL_PATH = "/usr/share/rpcd/acl.d/iploom.json"
LEGACY_ACL_PATH = "/usr/share/rpcd/acl.d/luci-base.json"
SYSCTL_PATH = "/etc/sysctl.d/99-iploom.conf"
FLOWD_PATH = "/usr/bin/iploom-flowd"
FLOWD_DRAIN_PATH = "/usr/bin/iploom-flow-drain"
FLOWD_INIT_PATH = "/etc/init.d/iploom-flowd"
MIN_FREE_KB_DEFAULT = 2048  # Warn below 2 MB free on /overlay

FLOWD_SCRIPT = """#!/bin/sh
LOG="/tmp/iploom_flows.log"
MAX_BYTES=2097152
/usr/sbin/conntrack -E -e DESTROY 2>/dev/null | /usr/bin/awk -v logf="$LOG" -v maxb="$MAX_BYTES" '
function is_priv(ip) {
  return (ip ~ /^10\\./ || ip ~ /^192\\.168\\./ || ip ~ /^172\\.(1[6-9]|2[0-9]|3[01])\\./ || ip ~ /^fd/ || ip ~ /^fc/)
}
function is_non_global(ip) {
  return (is_priv(ip) || ip ~ /^127\\./ || ip ~ /^169\\.254\\./ || ip ~ /^2(2[4-9]|3[0-9])\\./ || ip ~ /^255\\./ || ip ~ /^fe80:/ || ip ~ /^ff/ || ip ~ /^::1$/)
}
{
  ns=0; nd=0; nb=0
  for (i=1; i<=NF; i++) {
    if (substr($i,1,4)=="src=") { ns++; s[ns]=substr($i,5) }
    else if (substr($i,1,4)=="dst=") { nd++; d[nd]=substr($i,5) }
    else if (substr($i,1,6)=="bytes=") { nb++; b[nb]=substr($i,7)+0 }
  }
  if (ns>=1 && nd>=1 && nb>=2 && is_priv(s[1]) && !is_non_global(d[1]) && (b[1]>0 || b[2]>0)) {
    printf "%s %s %.0f %.0f\\n", s[1], d[1], b[1], b[2] >> logf
    close(logf)
    c++
    if (c % 200 == 0) {
      cmd = "wc -c < " logf " 2>/dev/null"
      cmd | getline sz
      close(cmd)
      if (sz+0 > maxb) {
        print "" > logf
        close(logf)
      }
    }
  }
}'
"""

FLOWD_DRAIN_SCRIPT = """#!/bin/sh
LOG="/tmp/iploom_flows.log"
DRAIN="/tmp/iploom_flows.drain"
[ -s "$LOG" ] || exit 0
mv "$LOG" "$DRAIN" 2>/dev/null || exit 0
/usr/bin/awk 'NF>=4 {
  k = $1 " " $2
  tx[k] += $3+0
  rx[k] += $4+0
} END {
  for (k in tx) printf "%s %.0f %.0f\\n", k, tx[k], rx[k]
}' "$DRAIN"
rm -f "$DRAIN"
"""

FLOWD_INIT_SCRIPT = """#!/bin/sh /etc/rc.common
START=95
USE_PROCD=1
start_service() {
  procd_open_instance
  procd_set_param command /usr/bin/iploom-flowd
  procd_set_param respawn
  procd_close_instance
}
"""

REQUIRED_EXEC_PATHS = [
    "/usr/sbin/nlbw",
    "/sbin/uci",
    "/bin/sh",
    "/etc/init.d/firewall",
    "/usr/sbin/conntrack",
]

IPLOOM_ACL_CONTENT = {
    "iploom": {
        "description": "IPLoom bandwidth monitoring, conntrack, and firewall control",
        "read": {
            "file": {
                "/": ["list"],
                "/*": ["list"],
                "/usr/sbin/nlbw": ["exec"],
                "/sbin/uci": ["exec"],
                "/bin/sh": ["exec"],
                "/etc/init.d/firewall": ["exec"],
                "/usr/sbin/conntrack": ["exec"],
            }
        },
    }
}


def _is_valid_host(host: str) -> bool:
    h = (host or "").strip()
    if not h:
        return False
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        # Allow safe RFC 1123 hostnames (e.g. openwrt.lan)
        return bool(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*", h))


def _exec_cmd(client: paramiko.SSHClient, cmd: str, timeout: int = 30) -> Tuple[int, str, str]:
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    try:
        stdin.close()
    except Exception:
        pass
    out = stdout.read().decode("utf-8", errors="replace").strip()
    err = stderr.read().decode("utf-8", errors="replace").strip()
    rc = stdout.channel.recv_exit_status()
    return rc, out, err


def _connect_ssh(
    host: str,
    port: int,
    username: Optional[str],
    password: Optional[str],
    pkey: Optional[paramiko.PKey],
    trust_fingerprint: Optional[str],
) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    kh_path: Path = _known_hosts_path()
    host_entry = _host_key_entry(host, port)

    with _known_hosts_lock:
        client.get_host_keys().clear()
        if kh_path.exists():
            client.load_host_keys(str(kh_path))
        if trust_fingerprint:
            existing_map = client.get_host_keys().lookup(host_entry)
            if existing_map:
                actual_mismatch = any(_key_fingerprint(k) != trust_fingerprint for k in existing_map.values())
                if actual_mismatch:
                    host_keys = paramiko.HostKeys()
                    if kh_path.exists():
                        host_keys.load(str(kh_path))
                    if host_entry in host_keys:
                        del host_keys[host_entry]
                    host_keys.save(str(kh_path))
                    client.get_host_keys().clear()
                    if kh_path.exists():
                        client.load_host_keys(str(kh_path))

    client.set_missing_host_key_policy(_TOFUHostKeyPolicy(trust_fingerprint, kh_path))

    try:
        client.connect(
            host,
            port=port,
            username=username,
            password=password if pkey is None else None,
            pkey=pkey,
            timeout=12,
            banner_timeout=12,
            auth_timeout=12,
            allow_agent=False,
            look_for_keys=False,
        )
        return client
    except paramiko.AuthenticationException:
        # Fresh/default OpenWrt Dropbear installs with no root password often
        # expect SSH "none" auth rather than password="".
        transport = client.get_transport()
        if pkey is None and password == "" and username and transport and transport.is_active():
            try:
                transport.auth_none(username)
                if transport.is_authenticated():
                    return client
            except paramiko.SSHException:
                pass
        client.close()
        raise
    except paramiko.BadHostKeyException as e:
        client.close()
        raise _HostKeyVerificationRequired(
            status_kind="mismatch",
            host=host_entry,
            key_type=e.key.get_name(),
            fingerprint=_key_fingerprint(e.key),
            expected_fingerprint=_key_fingerprint(e.expected_key),
        )
    except Exception:
        client.close()
        raise


def _parse_board_info(raw: str) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        rel = data.get("release") or {}
        return {
            "hostname": data.get("hostname"),
            "model": data.get("model"),
            "release": rel.get("description") or rel.get("version"),
            "target": rel.get("target"),
            "architecture": data.get("system"),
        }
    except Exception:
        return {}


def _check_acl_file(client: paramiko.SSHClient, path: str) -> Tuple[bool, List[str], Optional[str]]:
    """Return (exists_and_valid, missing_exec_paths, error_msg)."""
    rc, out, _ = _exec_cmd(client, f"cat {shlex.quote(path)} 2>/dev/null")
    if rc != 0 or not out:
        return False, list(REQUIRED_EXEC_PATHS), None
    try:
        data = json.loads(out)
    except json.JSONDecodeError as e:
        return False, list(REQUIRED_EXEC_PATHS), f"Invalid JSON in {path}: {e}"

    allowed: set[str] = set()
    if isinstance(data, dict):
        for section in data.values():
            if not isinstance(section, dict):
                continue
            read_block = section.get("read")
            if isinstance(read_block, dict) and isinstance(read_block.get("file"), dict):
                for file_path, perms in read_block["file"].items():
                    if isinstance(perms, list) and "exec" in perms:
                        allowed.add(file_path)

    missing = [p for p in REQUIRED_EXEC_PATHS if p not in allowed]
    return True, missing, None


def _is_pkg_installed(client: paramiko.SSHClient, pkg_mgr: str, pkg: str) -> bool:
    if pkg_mgr == "opkg":
        rc, out, _ = _exec_cmd(client, f"opkg status {shlex.quote(pkg)} 2>/dev/null")
        return rc == 0 and "Status:" in out and "installed" in out
    if pkg_mgr == "apk":
        rc, out, _ = _exec_cmd(client, f"apk info -e {shlex.quote(pkg)} 2>/dev/null")
        return rc == 0 and bool(out.strip())
    return False


def _inspect_router(client: paramiko.SSHClient, include_luci_app: bool) -> Dict[str, Any]:
    """Run strictly read-only inspection against an OpenWrt router."""
    _, board_raw, _ = _exec_cmd(client, "ubus call system board 2>/dev/null")
    router_info = _parse_board_info(board_raw)

    # Detect package manager (opkg on <=24.x, apk on newer OpenWrt)
    rc_opkg, _, _ = _exec_cmd(client, "command -v opkg >/dev/null 2>&1")
    rc_apk, _, _ = _exec_cmd(client, "command -v apk >/dev/null 2>&1")
    if rc_opkg == 0:
        pkg_mgr = "opkg"
    elif rc_apk == 0:
        pkg_mgr = "apk"
    else:
        pkg_mgr = "unknown"
    router_info["pkg_manager"] = pkg_mgr

    # Free space on /overlay (fallback to /)
    _, df_out, _ = _exec_cmd(client, "df -k /overlay 2>/dev/null | tail -n 1")
    if not df_out:
        _, df_out, _ = _exec_cmd(client, "df -k / 2>/dev/null | tail -n 1")
    free_kb: Optional[int] = None
    parts = df_out.split()
    if len(parts) >= 4:
        try:
            free_kb = int(parts[3])
        except ValueError:
            free_kb = None
    router_info["free_kb"] = free_kb

    # Package checks
    desired_pkgs = ["nlbwmon", "rpcd-mod-file", "conntrack"]
    if include_luci_app:
        desired_pkgs.append("luci-app-nlbwmon")

    pkg_states: Dict[str, bool] = {}
    for pkg in desired_pkgs:
        pkg_states[pkg] = _is_pkg_installed(client, pkg_mgr, pkg) if pkg_mgr in ("opkg", "apk") else False

    # nlbwmon service state
    rc_en, _, _ = _exec_cmd(client, "/etc/init.d/nlbwmon enabled >/dev/null 2>&1")
    nlbw_enabled = rc_en == 0
    rc_run, _, _ = _exec_cmd(client, "/etc/init.d/nlbwmon running >/dev/null 2>&1")
    nlbw_running = rc_run == 0

    # conntrack byte accounting sysctl state
    _, ct_live, _ = _exec_cmd(client, "sysctl -n net.netfilter.nf_conntrack_acct 2>/dev/null")
    conntrack_live_on = ct_live.strip() == "1"
    rc_ct_file, ct_file_out, _ = _exec_cmd(
        client, f"cat {shlex.quote(SYSCTL_PATH)} 2>/dev/null"
    )
    conntrack_persisted = rc_ct_file == 0 and "net.netfilter.nf_conntrack_acct=1" in ct_file_out.replace(" ", "")

    # ACL checks (prefer drop-in iploom.json, also recognize existing legacy luci-base.json grants)
    dropin_ok, dropin_missing, dropin_err = _check_acl_file(client, ACL_PATH)
    legacy_ok, legacy_missing, _ = _check_acl_file(client, LEGACY_ACL_PATH)
    acl_satisfied_by = None
    if dropin_ok and not dropin_missing:
        acl_satisfied_by = "drop-in"
    elif legacy_ok and not legacy_missing:
        acl_satisfied_by = "legacy"

    # rpcd running check
    rc_rpcd, _, _ = _exec_cmd(client, "/etc/init.d/rpcd running >/dev/null 2>&1")
    rpcd_running = rc_rpcd == 0

    # iploom-flowd (conntrack DESTROY event collector) check
    rc_fd_files, _, _ = _exec_cmd(
        client,
        f"[ -x {shlex.quote(FLOWD_PATH)} ] && [ -x {shlex.quote(FLOWD_DRAIN_PATH)} ] && [ -x {shlex.quote(FLOWD_INIT_PATH)} ]",
    )
    flowd_installed = rc_fd_files == 0
    rc_fd_en, _, _ = _exec_cmd(client, f"{shlex.quote(FLOWD_INIT_PATH)} enabled >/dev/null 2>&1")
    flowd_enabled = rc_fd_en == 0
    rc_fd_run, _, _ = _exec_cmd(client, f"{shlex.quote(FLOWD_INIT_PATH)} running >/dev/null 2>&1")
    flowd_running = rc_fd_run == 0
    flowd_ok = flowd_installed and flowd_enabled and flowd_running

    # Build checks list & exact command preview
    checks: List[Dict[str, Any]] = []
    commands_preview: List[str] = []
    missing_pkgs = [p for p, installed in pkg_states.items() if not installed]

    # 1. Flash space
    if free_kb is None:
        checks.append({
            "id": "flash_space",
            "title": "Router Flash Space",
            "status": "warning",
            "detail": "Could not determine free overlay space.",
        })
    elif free_kb < MIN_FREE_KB_DEFAULT and missing_pkgs:
        checks.append({
            "id": "flash_space",
            "title": "Router Flash Space",
            "status": "warning",
            "detail": f"Only {free_kb / 1024:.1f} MB free on /overlay (recommended ≥ 2.0 MB to install packages).",
        })
    else:
        checks.append({
            "id": "flash_space",
            "title": "Router Flash Space",
            "status": "ok",
            "detail": f"{free_kb / 1024:.1f} MB free on /overlay.",
        })

    # 2. Packages
    if missing_pkgs:
        if pkg_mgr == "opkg":
            commands_preview.append("opkg update")
            commands_preview.append(f"opkg install {' '.join(missing_pkgs)}")
        elif pkg_mgr == "apk":
            commands_preview.append("apk update")
            commands_preview.append(f"apk add {' '.join(missing_pkgs)}")

    for pkg in desired_pkgs:
        installed = pkg_states[pkg]
        checks.append({
            "id": f"pkg_{pkg}",
            "title": f"Package: {pkg}",
            "status": "ok" if installed else ("error" if pkg_mgr == "unknown" else "pending"),
            "detail": "Installed" if installed else (
                "No opkg/apk package manager detected" if pkg_mgr == "unknown" else "Will be installed"
            ),
        })

    # 3. nlbwmon service
    nlbw_ok = nlbw_enabled and nlbw_running
    if not nlbw_ok:
        commands_preview.append("/etc/init.d/nlbwmon enable && /etc/init.d/nlbwmon start")
    checks.append({
        "id": "svc_nlbwmon",
        "title": "Service: nlbwmon",
        "status": "ok" if nlbw_ok else "pending",
        "detail": "Enabled and running" if nlbw_ok else f"Enabled: {'yes' if nlbw_enabled else 'no'}, Running: {'yes' if nlbw_running else 'no'}",
    })

    # 4. conntrack byte accounting
    ct_ok = conntrack_live_on and conntrack_persisted
    if not ct_ok:
        commands_preview.append(f"echo 'net.netfilter.nf_conntrack_acct=1' > {SYSCTL_PATH}")
        commands_preview.append("sysctl -w net.netfilter.nf_conntrack_acct=1")
    checks.append({
        "id": "sysctl_conntrack",
        "title": "Kernel: nf_conntrack_acct=1",
        "status": "ok" if ct_ok else "pending",
        "detail": "Enabled live and persisted" if ct_ok else f"Live: {'1' if conntrack_live_on else '0'}, Persisted: {'yes' if conntrack_persisted else 'no'}",
    })

    # 5. RPCD ACL permissions
    if acl_satisfied_by == "drop-in":
        acl_status = "ok"
        acl_detail = f"Configured via drop-in {ACL_PATH}"
    elif acl_satisfied_by == "legacy":
        acl_status = "ok"
        acl_detail = f"All required exec permissions found in {LEGACY_ACL_PATH}"
    else:
        acl_status = "pending"
        missing_str = ", ".join(dropin_missing) if dropin_missing else "ACL file missing"
        acl_detail = f"{dropin_err + ' — ' if dropin_err else ''}Will create drop-in {ACL_PATH} (missing: {missing_str})"
        commands_preview.append(f"write validated JSON to {ACL_PATH}")
        commands_preview.append("/etc/init.d/rpcd restart")

    checks.append({
        "id": "rpcd_acl",
        "title": "RPCD Exec Permissions (ACL)",
        "status": acl_status,
        "detail": acl_detail,
    })

    # 6. rpcd service
    checks.append({
        "id": "svc_rpcd",
        "title": "Service: rpcd",
        "status": "ok" if rpcd_running else "pending",
        "detail": "Running" if rpcd_running else "Not running — will restart",
    })
    if not rpcd_running and "/etc/init.d/rpcd restart" not in commands_preview:
        commands_preview.append("/etc/init.d/rpcd restart")

    # 7. iploom-flowd collector (nlbwmon-parity conntrack DESTROY stream)
    if not flowd_ok:
        commands_preview.append(f"write {FLOWD_PATH}, {FLOWD_DRAIN_PATH}, {FLOWD_INIT_PATH}")
        commands_preview.append(f"{FLOWD_INIT_PATH} enable && {FLOWD_INIT_PATH} restart")
    checks.append({
        "id": "svc_flowd",
        "title": "Service: iploom-flowd (DESTROY stream)",
        "status": "ok" if flowd_ok else "pending",
        "detail": "Installed, enabled, and running" if flowd_ok else (
            f"Installed: {'yes' if flowd_installed else 'no'}, "
            f"Enabled: {'yes' if flowd_enabled else 'no'}, "
            f"Running: {'yes' if flowd_running else 'no'}"
        ),
    })

    return {
        "router": router_info,
        "checks": checks,
        "commands_preview": commands_preview,
        "missing_pkgs": missing_pkgs,
        "nlbw_ok": nlbw_ok,
        "ct_ok": ct_ok,
        "flowd_ok": flowd_ok,
        "acl_satisfied_by": acl_satisfied_by,
        "rpcd_running": rpcd_running,
        "changes_needed": len(commands_preview),
    }


def _apply_changes(
    client: paramiko.SSHClient,
    state: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], bool]:
    """Execute only the missing/out-of-date provisioning steps safely."""
    logs: List[Dict[str, Any]] = []
    has_error = False
    pkg_mgr = state["router"].get("pkg_manager", "unknown")
    missing_pkgs: List[str] = state["missing_pkgs"]

    def _log(step_id: str, title: str, command: str, rc: int, out: str, err: str):
        nonlocal has_error
        ok = rc == 0
        if not ok:
            has_error = True
        logs.append({
            "id": step_id,
            "title": title,
            "command": command,
            "exit_code": rc,
            "ok": ok,
            "output": (out + ("\n" + err if err else "")).strip(),
        })

    # 1. Install missing packages (targeted only, never upgrade)
    if missing_pkgs:
        if pkg_mgr not in ("opkg", "apk"):
            _log("pkg_install", "Install Packages", "opkg/apk", 1, "", "No supported package manager found.")
            return logs, True

        update_cmd = "opkg update" if pkg_mgr == "opkg" else "apk update"
        rc, out, err = _exec_cmd(client, update_cmd, timeout=90)
        _log("pkg_update", "Update Package Index", update_cmd, rc, out, err)
        if rc != 0:
            return logs, True

        pkgs_quoted = " ".join(shlex.quote(p) for p in missing_pkgs)
        install_cmd = f"opkg install {pkgs_quoted}" if pkg_mgr == "opkg" else f"apk add {pkgs_quoted}"
        rc, out, err = _exec_cmd(client, install_cmd, timeout=180)
        _log("pkg_install", f"Install {', '.join(missing_pkgs)}", install_cmd, rc, out, err)
        if rc != 0:
            return logs, True

    # 2. Enable & start nlbwmon
    if not state["nlbw_ok"] or "nlbwmon" in missing_pkgs:
        cmd = "/etc/init.d/nlbwmon enable && /etc/init.d/nlbwmon start"
        rc, out, err = _exec_cmd(client, cmd, timeout=30)
        if rc != 0:
            # Try restart in case already running with stale config
            rc, out, err = _exec_cmd(client, "/etc/init.d/nlbwmon enable && /etc/init.d/nlbwmon restart", timeout=30)
        _log("svc_nlbwmon", "Enable & Start nlbwmon", cmd, rc, out, err)

    # 3. Enable conntrack byte accounting (drop-in sysctl file + live)
    if not state["ct_ok"]:
        cmd = (
            f"mkdir -p /etc/sysctl.d && "
            f"printf 'net.netfilter.nf_conntrack_acct=1\\n' > {shlex.quote(SYSCTL_PATH)} && "
            f"sysctl -w net.netfilter.nf_conntrack_acct=1"
        )
        rc, out, err = _exec_cmd(client, cmd, timeout=20)
        _log("sysctl_conntrack", "Enable conntrack Byte Accounting", cmd, rc, out, err)

    # 4. Write validated drop-in RPCD ACL file (never touches luci-base.json)
    need_rpcd_restart = not state["rpcd_running"]
    if not state["acl_satisfied_by"]:
        acl_json = json.dumps(IPLOOM_ACL_CONTENT, indent=2) + "\n"
        tmp_path = f"{ACL_PATH}.tmp"
        bak_path = f"{ACL_PATH}.bak"
        # Atomic write with backup and jsonfilter syntax validation when available
        write_cmd = (
            f"set -e; "
            f"mkdir -p /usr/share/rpcd/acl.d; "
            f"[ -f {shlex.quote(ACL_PATH)} ] && cp {shlex.quote(ACL_PATH)} {shlex.quote(bak_path)} || true; "
            f"cat <<'IPLOOM_EOF' > {shlex.quote(tmp_path)}\n{acl_json}IPLOOM_EOF\n"
            f"if command -v jsonfilter >/dev/null 2>&1; then jsonfilter -i {shlex.quote(tmp_path)} -e '@' >/dev/null; fi; "
            f"chmod 644 {shlex.quote(tmp_path)}; "
            f"mv {shlex.quote(tmp_path)} {shlex.quote(ACL_PATH)}"
        )
        rc, out, err = _exec_cmd(client, write_cmd, timeout=20)
        if rc != 0:
            # Clean up temp file if validation failed
            _exec_cmd(client, f"rm -f {shlex.quote(tmp_path)}", timeout=10)
        _log("rpcd_acl", f"Write Drop-in ACL ({ACL_PATH})", f"write validated {ACL_PATH}", rc, out, err)
        if rc == 0:
            need_rpcd_restart = True

    # 5. Restart rpcd if ACL changed or service wasn't running
    if need_rpcd_restart:
        cmd = "/etc/init.d/rpcd restart"
        rc, out, err = _exec_cmd(client, cmd, timeout=20)
        if rc != 0 and not state["acl_satisfied_by"]:
            # Roll back ACL file if rpcd failed to restart
            rollback = (
                f"if [ -f {shlex.quote(ACL_PATH)}.bak ]; then mv {shlex.quote(ACL_PATH)}.bak {shlex.quote(ACL_PATH)}; "
                f"else rm -f {shlex.quote(ACL_PATH)}; fi; /etc/init.d/rpcd restart"
            )
            _exec_cmd(client, rollback, timeout=20)
            err = (err + "\nRolled back ACL file after rpcd restart failure.").strip()
        _log("svc_rpcd", "Restart rpcd", cmd, rc, out, err)

    # 6. Install & start iploom-flowd (conntrack -E -e DESTROY event collector)
    if not state.get("flowd_ok"):
        cmd = (
            f"set -e; "
            f"cat <<'IPLOOM_EOF' > {shlex.quote(FLOWD_PATH)}\n{FLOWD_SCRIPT}IPLOOM_EOF\n"
            f"chmod 755 {shlex.quote(FLOWD_PATH)}; "
            f"cat <<'IPLOOM_EOF' > {shlex.quote(FLOWD_DRAIN_PATH)}\n{FLOWD_DRAIN_SCRIPT}IPLOOM_EOF\n"
            f"chmod 755 {shlex.quote(FLOWD_DRAIN_PATH)}; "
            f"cat <<'IPLOOM_EOF' > {shlex.quote(FLOWD_INIT_PATH)}\n{FLOWD_INIT_SCRIPT}IPLOOM_EOF\n"
            f"chmod 755 {shlex.quote(FLOWD_INIT_PATH)}; "
            f"{shlex.quote(FLOWD_INIT_PATH)} enable && {shlex.quote(FLOWD_INIT_PATH)} restart"
        )
        rc, out, err = _exec_cmd(client, cmd, timeout=30)
        _log("svc_flowd", "Install & Start iploom-flowd", f"install + start {FLOWD_PATH}", rc, out, err)

    return logs, has_error


def provision_openwrt_router(
    host: str,
    port: int = 22,
    username: Optional[str] = "root",
    password: Optional[str] = None,
    profile_id: Optional[str] = None,
    key_id: Optional[str] = None,
    trust_fingerprint: Optional[str] = None,
    mode: str = "dry_run",
    include_luci_app: bool = False,
) -> Dict[str, Any]:
    """Run OpenWrt dry-run inspection or guarded provisioning over SSH."""
    clean_host = (host or "").strip()
    if not _is_valid_host(clean_host):
        raise ValueError("Invalid router host or IP address.")
    if not (1 <= int(port) <= 65535):
        raise ValueError("SSH port must be between 1 and 65535.")
    if mode not in ("dry_run", "apply"):
        raise ValueError("Mode must be 'dry_run' or 'apply'.")

    creds = _resolve_credentials(
        clean_host,
        int(port),
        {
            "username": username or "root",
            "password": password,
            "profile_id": profile_id,
            "key_id": key_id,
        },
    )
    if not creds.get("username"):
        raise ValueError("SSH username is required.")
    if creds.get("password") is None and not creds.get("pkey"):
        raise ValueError("SSH password (may be empty) or saved SSH key/profile is required.")

    client: Optional[paramiko.SSHClient] = None
    try:
        client = _connect_ssh(
            clean_host,
            int(port),
            creds["username"],
            creds.get("password"),
            creds.get("pkey"),
            trust_fingerprint,
        )
    except _HostKeyVerificationRequired as hk:
        return {
            "status": "host_key_verify",
            "host_key": {
                "status": hk.status_kind,
                "host": hk.host,
                "key_type": hk.key_type,
                "fingerprint": hk.fingerprint,
                "expected_fingerprint": hk.expected_fingerprint,
            },
        }
    except paramiko.AuthenticationException:
        raise PermissionError("SSH authentication failed. Check username, password, or SSH key.")
    except Exception as e:
        raise ConnectionError(f"Could not connect to {clean_host}:{port} via SSH: {e}")

    try:
        before = _inspect_router(client, include_luci_app=include_luci_app)
        if mode == "dry_run" or before["changes_needed"] == 0:
            return {
                "status": "ok",
                "mode": mode,
                "router": before["router"],
                "checks": before["checks"],
                "commands_preview": before["commands_preview"],
                "changes_needed": before["changes_needed"],
                "logs": [],
            }

        logs, has_error = _apply_changes(client, before)
        after = _inspect_router(client, include_luci_app=include_luci_app)
        return {
            "status": "error" if has_error else ("ok" if after["changes_needed"] == 0 else "partial"),
            "mode": mode,
            "router": after["router"],
            "checks": after["checks"],
            "commands_preview": after["commands_preview"],
            "changes_needed": after["changes_needed"],
            "logs": logs,
        }
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
