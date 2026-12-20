import asyncio
import logging
import json
from datetime import datetime, timezone, timedelta
from app.core.date_utils import now as utc_now
from app.core.db import get_connection, commit
from app.services.workers.scan_runner import enqueue_scan
from app.services.workers.integrations.openwrt_worker import check_openwrt_schedule, trigger_openwrt
from app.services.workers.integrations.adguard_worker import check_adguard_schedule, trigger_adguard
from app.services.workers.integrations.deco_worker import check_deco_schedule, trigger_deco
from app.services.workers.integrations.tailscale_worker import check_tailscale_schedule, trigger_tailscale
import time

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 5

# Concurrency guard for background tasks (shared across all workers)
active_tasks = set()
_last_dns_anomaly_check = [0.0]


async def scheduler_loop():
    from app.services.mqtt import MQTTManager
    from app.services.internet_schedules import check_and_apply_schedules
    from app.services.internet_quotas import check_and_apply_quotas
    from app.services.policy import apply_device_policy
    
    last_convergence = 0
    while True:
        try:
            # 1. Handle background scan schedules & Integrations
            await handle_schedules()
            
            # 2. Handle Internet Access Schedules
            await check_and_apply_schedules()
            
            # 3. Handle Internet Data Quotas
            await check_and_apply_quotas()
            
            # 4. Periodically ensure policy convergence (every 60s)
            # Only fetch devices whose effective blocked flag drifted from policy flags
            if time.time() - last_convergence > 60:
                last_convergence = time.time()
                try:
                    def _fetch_drifted_device_ids():
                        c = get_connection()
                        try:
                            rows = c.execute(
                                """
                                SELECT id FROM devices
                                WHERE COALESCE(is_blocked, FALSE) != (
                                    (
                                        COALESCE(is_manual_block, FALSE)
                                        OR COALESCE(is_scheduled_block, FALSE)
                                        OR COALESCE(is_quota_exceeded, FALSE)
                                    )
                                    AND NOT COALESCE(is_manual_unblock, FALSE)
                                )
                                """
                            ).fetchall()
                            return [r[0] for r in rows]
                        finally:
                            c.close()

                    dev_ids = await asyncio.to_thread(_fetch_drifted_device_ids)
                    for dev_id in dev_ids:
                        await apply_device_policy(dev_id)
                except Exception as e:
                    logger.error(f"Error in policy convergence task: {e}")

            # 5. Check MQTT Health (offload sync check from event loop)
            await asyncio.to_thread(MQTTManager.get_instance().check_health)
            
        except Exception as e:
            logger.error(f"Error in scheduler_loop: {e}")
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


async def handle_schedules():
    def sync_check():
        conn = get_connection()
        try:
            now = utc_now()
            
            # 1. Fetch Config for Global Discovery
            config_rows = conn.execute("SELECT key, value FROM config WHERE key IN ('scan_subnets', 'scan_interval', 'last_discovery_run_at')").fetchall()
            config = {r[0]: r[1] for r in config_rows}
            
            scan_subnets_raw = config.get('scan_subnets')
            try:
                scan_interval = max(10, int(config.get('scan_interval', '300')))
            except (TypeError, ValueError):
                scan_interval = 300
            last_run_str = config.get('last_discovery_run_at')
            
            last_run = None
            if last_run_str:
                try:
                    last_run = datetime.fromisoformat(last_run_str.replace('Z', '+00:00'))
                    if last_run.tzinfo is None: last_run = last_run.replace(tzinfo=timezone.utc)
                except: pass
                
            trigger_global = False
            target_for_global = None
            if scan_subnets_raw:
                try:
                    subnets = json.loads(scan_subnets_raw)
                    if isinstance(subnets, list) and subnets:
                        target_for_global = " ".join(sorted([s.strip() for s in subnets if s.strip()]))
                except:
                    target_for_global = scan_subnets_raw.strip()

            if target_for_global:
                if last_run is None:
                    logger.info("No last run record found for global discovery. Triggering now.")
                    trigger_global = True
                elif now >= last_run + timedelta(seconds=scan_interval):
                    diff = (now - last_run).total_seconds()
                    logger.info(f"Global discovery interval reached ({diff}s since last run, interval: {scan_interval}s). Triggering.")
                    trigger_global = True
                else:
                    pass
            elif scan_subnets_raw:
                 # Subnets are empty or invalid, don't spam.
                 pass

            # 2. Handle specific schedules
            rows = conn.execute(
                """
                SELECT id, scan_type, target, interval_seconds
                FROM scan_schedules
                WHERE enabled = TRUE AND (next_run_at IS NULL OR next_run_at <= ?)
                """,
                [now],
            ).fetchall()
            
            # 3. Check integration schedules
            do_openwrt, openwrt_conf = check_openwrt_schedule(conn, now, active_tasks)
            do_adguard, adguard_conf = check_adguard_schedule(conn, now, active_tasks)
            do_deco, deco_conf = check_deco_schedule(conn, now, active_tasks)
            do_tailscale, tailscale_conf = check_tailscale_schedule(conn, now, active_tasks)

            do_pihole, pihole_conf = False, {}
            try:
                ph_row = conn.execute("SELECT config FROM integrations WHERE name = 'pihole'").fetchone()
                if ph_row and ph_row[0]:
                    ph_cfg = json.loads(ph_row[0])
                    if ph_cfg.get("enabled", True) and ph_cfg.get("verified") and ph_cfg.get("url") and "pihole" not in active_tasks:
                        interval_mins = max(1, int(ph_cfg.get("interval", 5)))
                        last_str = ph_cfg.get("last_run") or ph_cfg.get("last_sync")
                        if not last_str:
                            do_pihole, pihole_conf = True, ph_cfg
                        else:
                            from app.core.date_utils import parse_iso_utc
                            if (now - parse_iso_utc(last_str)).total_seconds() >= interval_mins * 60:
                                do_pihole, pihole_conf = True, ph_cfg
            except Exception as e:
                logger.error(f"Error checking Pi-hole schedule: {e}")

            return trigger_global, target_for_global, rows, now, do_openwrt, openwrt_conf, do_adguard, adguard_conf, do_deco, deco_conf, do_tailscale, tailscale_conf, do_pihole, pihole_conf
        finally:
            conn.close()

    (trigger_global, target_for_global, schedule_rows, now,
     do_openwrt, openwrt_conf, do_adguard, adguard_conf,
     do_deco, deco_conf, do_tailscale, tailscale_conf,
     do_pihole, pihole_conf) = await asyncio.to_thread(sync_check)

    if trigger_global and target_for_global:
        # Update the timestamp regardless of enqueue success to prevent retry loop.
        await enqueue_scan(target_for_global, "arp")
        
        def update_last_run():
            conn = get_connection()
            try:
                conn.execute("INSERT OR REPLACE INTO config (key, value, updated_at) VALUES ('last_discovery_run_at', ?, ?)", [now.isoformat(), now])
                commit()
                logger.info("Global discovery timestamp updated in DB.")
            except Exception as e:
                logger.error(f"Failed to update global discovery timestamp: {e}")
            finally: conn.close()
        await asyncio.to_thread(update_last_run)

    for sched_id, scan_type, target, interval in schedule_rows:
        enqueued = await enqueue_scan(target, scan_type)
        if enqueued:
            def update_sched():
                conn = get_connection()
                try:
                    next_run_at = now + timedelta(seconds=interval)
                    conn.execute("UPDATE scan_schedules SET last_run_at = ?, next_run_at = ? WHERE id = ?", [now, next_run_at, sched_id])
                    commit()
                finally: conn.close()
            await asyncio.to_thread(update_sched)

    # Trigger integration syncs
    if do_openwrt:
        await trigger_openwrt(openwrt_conf, active_tasks)

    if do_adguard:
        await trigger_adguard(adguard_conf, active_tasks)

    if do_deco:
        await trigger_deco(deco_conf, active_tasks)

    if do_tailscale:
        await trigger_tailscale(tailscale_conf, active_tasks)

    if do_pihole and "pihole" not in active_tasks:
        async def _run_pihole():
            active_tasks.add("pihole")
            try:
                from app.services.integrations.pihole import PiHoleClient
                client = PiHoleClient(pihole_conf["url"], pihole_conf.get("password") or "")
                await asyncio.to_thread(client.sync)
            except Exception as e:
                logger.error(f"Pi-hole scheduled sync failed: {e}")
            finally:
                active_tasks.discard("pihole")
        asyncio.create_task(_run_pihole())

    # Periodic DNS anomaly alert check (every 15 minutes)
    now_mono = time.monotonic()
    if (now_mono - _last_dns_anomaly_check[0]) >= 900 and "dns_anomaly_check" not in active_tasks:
        _last_dns_anomaly_check[0] = now_mono
        async def _run_dns_anomaly_check():
            active_tasks.add("dns_anomaly_check")
            try:
                from app.core.dns_db import is_dns_connection_open
                if not is_dns_connection_open():
                    return
                from app.routers.dns_analytics import get_dns_anomalies
                from app.services.alerting import dispatch_alert
                res = await asyncio.to_thread(get_dns_anomalies, "1h")
                for item in (res.get("anomalies") or []):
                    if str(item.get("severity") or "").lower() == "high":
                        await dispatch_alert(
                            event_type="dns_anomaly",
                            title=f"DNS Anomaly: {item.get('title') or item.get('type') or 'High severity'}",
                            message=str(item.get("description") or item.get("domain") or "High-severity DNS anomaly detected."),
                            target=str(item.get("device_id") or item.get("domain") or "dns"),
                            severity="CRITICAL",
                            details=item,
                        )
            except Exception as e:
                logger.warning(f"DNS anomaly alert check failed: {e}")
            finally:
                active_tasks.discard("dns_anomaly_check")
        asyncio.create_task(_run_dns_anomaly_check())

    # Scheduled Daily / Weekly Network Digest
    if "network_digest" not in active_tasks:
        async def _run_digest_if_due():
            active_tasks.add("network_digest")
            try:
                from app.services.digest import get_digest_config, should_send_scheduled_digest, send_network_digest
                cfg = await asyncio.to_thread(get_digest_config)
                if should_send_scheduled_digest(cfg):
                    await send_network_digest()
            except Exception as e:
                logger.warning(f"Scheduled network digest failed: {e}")
            finally:
                active_tasks.discard("network_digest")
        asyncio.create_task(_run_digest_if_due())

    # Scheduled Wake-on-LAN jobs
    if "wol_schedules" not in active_tasks:
        async def _run_wol_schedules():
            active_tasks.add("wol_schedules")
            try:
                from app.core.date_utils import get_system_now
                from app.routers.tools import build_magic_packet, _send_udp_broadcast

                def _check_due():
                    conn = get_connection()
                    due = []
                    try:
                        now_local = get_system_now(conn)
                        cur_hhmm = now_local.strftime("%H:%M")
                        cur_day = str(now_local.weekday())
                        rows = conn.execute(
                            "SELECT id, name, mac, broadcast, port, time_hhmm, days, last_run_at FROM wol_schedules WHERE enabled = TRUE"
                        ).fetchall()
                        for wid, name, mac, bcast, port, hhmm, days, last_run in rows:
                            day_set = {d.strip() for d in str(days).split(",") if d.strip()}
                            if cur_day not in day_set or hhmm != cur_hhmm:
                                continue
                            if last_run and (utc_now().replace(tzinfo=None) - last_run.replace(tzinfo=None)).total_seconds() < 120:
                                continue
                            conn.execute("UPDATE wol_schedules SET last_run_at = ? WHERE id = ?", [utc_now(), wid])
                            due.append((wid, name, mac, bcast, int(port or 9)))
                        if due:
                            commit(conn)
                        return due
                    finally:
                        conn.close()

                due_jobs = await asyncio.to_thread(_check_due)
                for wid, name, mac, bcast, port in due_jobs:
                    try:
                        pkt = build_magic_packet(mac)
                        await asyncio.to_thread(_send_udp_broadcast, pkt, bcast, port)
                        logger.info(f"Scheduled WoL sent to {name} ({mac})")
                    except Exception as e:
                        logger.warning(f"Scheduled WoL failed for {name} ({mac}): {e}")
            except Exception as e:
                logger.warning(f"Scheduled WoL check failed: {e}")
            finally:
                active_tasks.discard("wol_schedules")
        asyncio.create_task(_run_wol_schedules())
