"""Per-device network discovery correlation and DNS internet usage analytics."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import re
import time
from typing import Any

from app.services.service_catalog import (
    BLOCKABLE_SERVICES,
    SERVICE_BY_GROUP_NAME,
    classify_domain,
)


KILLSWITCH_GROUP_NAME = "ncc_internet_blocked"
CUSTOM_DEVICE_GROUP_PREFIX = "ncc_dev_"

MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", re.IGNORECASE)

BLOCKED_QUERY_STATUSES = frozenset(
    {
        "GRAVITY",
        "REGEX",
        "DENYLIST",
        "EXTERNAL_BLOCKED_IP",
        "EXTERNAL_BLOCKED_NULL",
        "EXTERNAL_BLOCKED_NXRA",
        "EXTERNAL_BLOCKED_EDE15",
        "GRAVITY_CNAME",
        "REGEX_CNAME",
        "DENYLIST_CNAME",
    }
)

DDR_BYPASS_PROBE_DOMAINS = frozenset(
    {
        "_dns.resolver.arpa",
        "mask.icloud.com",
        "mask-h2.icloud.com",
        "use-application-dns.net",
    }
)


def is_valid_mac(value: str | None) -> bool:
    if not value:
        return False
    lowered = value.strip().lower()
    return bool(MAC_RE.match(lowered)) and lowered != "00:00:00:00:00:00"


def is_query_blocked(status: str | None) -> bool:
    if not status:
        return False
    upper = status.upper()
    return upper in BLOCKED_QUERY_STATUSES or "BLOCK" in upper or "DENY" in upper


def sanitize_device_group_name(device_key: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", device_key.strip().lower()).strip("_")
    return f"{CUSTOM_DEVICE_GROUP_PREFIX}{slug[:40]}"


def is_proxy_extender_mac_entry(ip_entries: list[dict[str, Any]]) -> bool:
    """
    Detect Wi-Fi range extender or proxy-ARP bridge entries where multiple
    distinct hostnames share a single translated Layer-2 MAC address.
    """
    distinct_names = {
        str(entry.get("name") or "").strip().lower()
        for entry in ip_entries
        if str(entry.get("name") or "").strip()
        and str(entry.get("name") or "").strip().lower()
        not in ("localhost", "localhost.lan")
    }
    return len(distinct_names) >= 2


def _pick_primary_ip(ip_entries: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    """Choose most-recently-seen LAN IPv4 (falling back to IPv6) and best hostname."""
    ipv4s: list[str] = []
    ipv6s: list[str] = []
    best_hostname = ""

    sorted_entries = sorted(
        ip_entries,
        key=lambda item: int(item.get("lastSeen") or 0),
        reverse=True,
    )
    for entry in sorted_entries:
        ip = str(entry.get("ip") or "").strip()
        if (
            not ip
            or ip in ("0.0.0.0", "::", "127.0.0.1", "::1")
            or ip.startswith("ff02:")
        ):
            continue
        name = str(entry.get("name") or "").strip()
        if name and not best_hostname:
            best_hostname = name
        if ":" in ip:
            if ip not in ipv6s:
                ipv6s.append(ip)
        else:
            if ip not in ipv4s:
                ipv4s.append(ip)

    all_ips = ipv4s + ipv6s
    primary = ipv4s[0] if ipv4s else (ipv6s[0] if ipv6s else "")
    return primary, all_ips, best_hostname


def _pick_active_ips(ip_entries: list[dict[str, Any]], now_ts: int) -> list[str]:
    """Return active IPs seen within the last 48 hours (always including the most recent IP)."""
    primary, all_ips, _ = _pick_primary_ip(ip_entries)
    if not all_ips:
        return []
    recent: list[str] = []
    for entry in ip_entries:
        ip = str(entry.get("ip") or "").strip()
        last_seen = int(entry.get("lastSeen") or 0)
        if (
            ip
            and ip in all_ips
            and (now_ts - last_seen) <= 172800
            and ip not in recent
        ):
            recent.append(ip)
    if primary and primary not in recent:
        recent.insert(0, primary)
    return recent


def _infer_device_type(hostname: str, vendor: str, display_name: str) -> str:
    combined = f"{hostname} {vendor} {display_name}".lower()
    if any(
        k in combined
        for k in ("iphone", "android", "pixel", "galaxy", "flip", "phone")
    ):
        return "phone"
    if any(k in combined for k in ("ipad", "tab", "tablet", "kindle")):
        return "tablet"
    if any(k in combined for k in ("macbook", "laptop", "thinkpad", "surface")):
        return "laptop"
    if any(k in combined for k in ("imac", "desktop", "workstation", "pc", "mini")):
        return "desktop"
    if any(
        k in combined
        for k in ("tv", "roku", "chromecast", "firetv", "appletv", "lg", "vizio", "bravia", "oled")
    ):
        return "tv"
    if any(
        k in combined
        for k in ("playstation", "xbox", "nintendo", "steamdeck", "console")
    ):
        return "console"
    if any(
        k in combined
        for k in (
            "espressif",
            "tuya",
            "shelly",
            "sonos",
            "nest",
            "ring",
            "hue",
            "echo",
            "iot",
            "cam",
            "thermostat",
            "extender",
            "repeater",
        )
    ):
        return "iot"
    return "device"


def correlate_devices(
    *,
    network_devices: list[dict[str, Any]],
    configured_clients: list[dict[str, Any]],
    groups: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    local_profiles: dict[str, dict[str, Any]],
    timed_pauses: dict[str, dict[str, Any]],
    global_blocked_services: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Merge Pi-hole /api/network/devices, /api/clients, /api/groups, recent /api/queries,
    and local SQLite profiles/timers into a unified device inventory.

    Splits shared Wi-Fi extender proxy-MAC entries into distinct per-host/per-IP devices
    and computes both device-scoped and effective (device + global) blocked services.
    """
    now = int(time.time())
    global_svcs = set(global_blocked_services or [])
    group_id_to_name: dict[int, str] = {
        int(g["id"]): str(g["name"])
        for g in groups
        if "id" in g and "name" in g and g.get("enabled", True)
    }

    client_by_id: dict[str, dict[str, Any]] = {}
    for c in configured_clients:
        cid = str(c.get("client") or "").strip().lower()
        if cid:
            client_by_id[cid] = c

    ip_query_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "queries_24h": 0,
            "blocked_24h": 0,
            "ddr_probe_24h": 0,
            "regular_24h": 0,
            "last_query_ts": 0,
            "services_counter": Counter(),
            "categories_counter": Counter(),
            "hostname": "",
        }
    )
    for q in queries:
        client_obj = q.get("client") or {}
        cip = str(client_obj.get("ip") or "").strip()
        if not cip or cip in ("0.0.0.0", "::", "127.0.0.1", "::1"):
            continue
        bucket = ip_query_stats[cip]
        bucket["queries_24h"] += 1
        fqdn = str(q.get("domain") or "").strip().lower().rstrip(".")
        if fqdn in DDR_BYPASS_PROBE_DOMAINS:
            bucket["ddr_probe_24h"] += 1
        elif not fqdn.endswith(".arpa"):
            bucket["regular_24h"] += 1

        q_ts = int(float(q.get("time") or 0))
        if q_ts > bucket["last_query_ts"]:
            bucket["last_query_ts"] = q_ts
        cname = str(client_obj.get("name") or "").strip()
        if cname and not bucket["hostname"]:
            bucket["hostname"] = cname
        if is_query_blocked(q.get("status")):
            bucket["blocked_24h"] += 1
        else:
            info = classify_domain(fqdn)
            cat = str(info["category"] or "General Web")
            bucket["categories_counter"][cat] += 1
            if info["service_id"] or cat not in (
                "System & Cloud",
                "Ads & Trackers",
                "General Web",
            ):
                bucket["services_counter"][str(info["service_name"])] += 1

    direct_net_entries: list[dict[str, Any]] = []
    proxy_ip_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for net_dev in network_devices:
        hwaddr_raw = str(net_dev.get("hwaddr") or "").strip().lower()
        ip_entries = list(net_dev.get("ips") or [])
        if hwaddr_raw == "00:00:00:00:00:00":
            continue
        if is_proxy_extender_mac_entry(ip_entries):
            for ip_item in ip_entries:
                ip_val = str(ip_item.get("ip") or "").strip()
                if not ip_val or ip_val in ("127.0.0.1", "::1", "0.0.0.0"):
                    continue
                hname = str(ip_item.get("name") or "").strip().lower() or ip_val
                proxy_ip_groups[hname].append(ip_item)
        else:
            direct_net_entries.append(net_dev)

    seen_ips: set[str] = set()
    seen_client_keys: set[str] = set()
    hostname_to_device: dict[str, dict[str, Any]] = {}
    unified: list[dict[str, Any]] = []

    def _build_device_dict(
        *,
        device_key: str,
        has_mac: bool,
        mac_str: str | None,
        ip_entries: list[dict[str, Any]],
        vendor: str,
        interface: str | None,
        first_seen: int,
        base_last_query: int,
        total_all_time: int,
    ) -> dict[str, Any] | None:
        primary_ip, all_ips, net_hostname = _pick_primary_ip(ip_entries)
        active_ips = _pick_active_ips(ip_entries, now)
        if not has_mac and not primary_ip:
            return None
        if primary_ip in ("127.0.0.1", "::1", "0.0.0.0"):
            return None

        for ip in all_ips:
            seen_ips.add(ip)

        matched_clients: list[dict[str, Any]] = []
        if has_mac and mac_str and mac_str in client_by_id:
            matched_clients.append(client_by_id[mac_str])
            seen_client_keys.add(mac_str)
        for ip in all_ips:
            if ip.lower() in client_by_id:
                mc = client_by_id[ip.lower()]
                if mc not in matched_clients:
                    matched_clients.append(mc)
                seen_client_keys.add(ip.lower())

        primary_client = matched_clients[0] if matched_clients else None
        matched_client_identifier = (
            str(primary_client.get("client"))
            if primary_client is not None
            else (mac_str if (has_mac and mac_str) else primary_ip)
        )

        merged_group_ids: set[int] = set()
        if matched_clients:
            for mc in matched_clients:
                merged_group_ids.update(int(gid) for gid in (mc.get("groups") or []))
        else:
            merged_group_ids.add(0)

        group_ids = sorted(merged_group_ids)
        group_names = [
            group_id_to_name[gid] for gid in group_ids if gid in group_id_to_name
        ]

        q_24h = 0
        b_24h = 0
        ddr_24h = 0
        reg_24h = 0
        last_q = base_last_query
        svc_counter: Counter[str] = Counter()
        cat_counter: Counter[str] = Counter()
        query_hostname = ""

        for ip in all_ips:
            if ip in ip_query_stats:
                st = ip_query_stats[ip]
                q_24h += int(st["queries_24h"])
                b_24h += int(st["blocked_24h"])
                ddr_24h += int(st["ddr_probe_24h"])
                reg_24h += int(st["regular_24h"])
                last_q = max(last_q, int(st["last_query_ts"]))
                svc_counter.update(st["services_counter"])
                cat_counter.update(st["categories_counter"])
                if st["hostname"] and not query_hostname:
                    query_hostname = st["hostname"]

        hostname = (
            net_hostname
            or query_hostname
            or str((primary_client or {}).get("name") or "")
        )
        profile = (
            local_profiles.get(device_key)
            or (local_profiles.get(primary_ip.lower()) if primary_ip else None)
            or {}
        )

        pihole_comment = str((primary_client or {}).get("comment") or "").strip()
        clean_comment = (
            ""
            if (
                pihole_comment.startswith("NCC Managed")
                or "[NCC-IP-Sync]" in pihole_comment
            )
            else pihole_comment
        )
        display_name = (
            str(profile.get("display_name") or "").strip()
            or clean_comment
            or hostname
            or (
                f"{vendor.split()[0]} Device ({primary_ip})"
                if vendor and primary_ip
                else ""
            )
            or primary_ip
            or device_key
        )
        profile_tag = str(profile.get("profile_tag") or "Unassigned")
        device_type = str(profile.get("device_type") or "") or _infer_device_type(
            hostname, vendor, display_name
        )

        is_killswitched = KILLSWITCH_GROUP_NAME in group_names
        pause_record = timed_pauses.get(device_key) or (
            timed_pauses.get(primary_ip.lower()) if primary_ip else None
        )
        paused_until = (
            int(pause_record["paused_until"])
            if pause_record and pause_record.get("paused_until")
            else None
        )
        if paused_until and paused_until <= now:
            paused_until = None

        blocked_services = sorted(
            {
                SERVICE_BY_GROUP_NAME[gname].id
                for gname in group_names
                if gname in SERVICE_BY_GROUP_NAME
            }
        )
        effective_blocked_services = sorted(set(blocked_services) | global_svcs)
        has_custom_dev_group = any(
            gname.startswith(CUSTOM_DEVICE_GROUP_PREFIX) for gname in group_names
        )

        if is_killswitched and paused_until:
            access_state = "paused"
        elif is_killswitched:
            access_state = "blocked"
        elif blocked_services or has_custom_dev_group:
            access_state = "restricted"
        else:
            access_state = "unrestricted"

        age = now - last_q if last_q > 0 else 999_999
        if age <= 900:
            online_status = "active"
        elif age <= 86400:
            online_status = "idle"
        else:
            online_status = "offline"

        dns_bypass_suspected = ddr_24h >= 2 and reg_24h == 0

        return {
            "device_key": device_key,
            "client_identifier": matched_client_identifier,
            "is_configured_client": len(matched_clients) > 0,
            "display_name": display_name,
            "hostname": hostname or None,
            "primary_ip": primary_ip or None,
            "active_ips": active_ips,
            "all_ips": all_ips,
            "mac_address": mac_str if has_mac else None,
            "vendor": vendor or None,
            "interface": interface,
            "profile_tag": profile_tag,
            "device_type": device_type,
            "owner_name": str(profile.get("owner_name") or ""),
            "notes": str(profile.get("notes") or ""),
            "online_status": online_status,
            "access_state": access_state,
            "internet_blocked": is_killswitched,
            "paused_until": paused_until,
            "pause_reason": str((pause_record or {}).get("reason") or ""),
            "dns_bypass_suspected": dns_bypass_suspected,
            "blocked_services": blocked_services,
            "effective_blocked_services": effective_blocked_services,
            "group_ids": group_ids,
            "first_seen": first_seen or None,
            "last_query": last_q or None,
            "total_queries_all_time": total_all_time,
            "queries_24h": q_24h,
            "blocked_24h": b_24h,
            "allowed_24h": max(0, q_24h - b_24h),
            "block_rate_24h": round((b_24h / q_24h) * 100.0, 1) if q_24h > 0 else 0.0,
            "top_services": [name for name, _ in svc_counter.most_common(4)],
            "top_category": cat_counter.most_common(1)[0][0] if cat_counter else None,
        }

    for net_dev in direct_net_entries:
        hwaddr_raw = str(net_dev.get("hwaddr") or "").strip().lower()
        has_mac = is_valid_mac(hwaddr_raw)
        ip_entries = list(net_dev.get("ips") or [])
        dev_key = hwaddr_raw if has_mac else _pick_primary_ip(ip_entries)[0].lower()
        built = _build_device_dict(
            device_key=dev_key,
            has_mac=has_mac,
            mac_str=hwaddr_raw if has_mac else None,
            ip_entries=ip_entries,
            vendor=str(net_dev.get("macVendor") or "").strip(),
            interface=net_dev.get("interface"),
            first_seen=int(net_dev.get("firstSeen") or 0),
            base_last_query=int(net_dev.get("lastQuery") or 0),
            total_all_time=int(net_dev.get("numQueries") or 0),
        )
        if built is not None:
            unified.append(built)
            if built.get("hostname"):
                hostname_to_device[str(built["hostname"]).lower()] = built

    for hname_key, proxy_ips in proxy_ip_groups.items():
        if hname_key in hostname_to_device:
            existing_dev = hostname_to_device[hname_key]
            extra_active = _pick_active_ips(proxy_ips, now)
            for ip in extra_active:
                if ip not in existing_dev["active_ips"]:
                    existing_dev["active_ips"].append(ip)
                if ip not in existing_dev["all_ips"]:
                    existing_dev["all_ips"].append(ip)
                seen_ips.add(ip)
            for entry in proxy_ips:
                seen_ips.add(str(entry.get("ip") or ""))
        else:
            primary_ip, _, _ = _pick_primary_ip(proxy_ips)
            if not primary_ip:
                continue
            built_ext = _build_device_dict(
                device_key=primary_ip.lower(),
                has_mac=False,
                mac_str=None,
                ip_entries=proxy_ips,
                vendor="Via Wi-Fi Extender",
                interface="eth0",
                first_seen=0,
                base_last_query=max(int(e.get("lastSeen") or 0) for e in proxy_ips),
                total_all_time=0,
            )
            if built_ext is not None:
                unified.append(built_ext)

    extra_ips = (set(ip_query_stats.keys()) - seen_ips) | {
        cid
        for cid in client_by_id
        if cid not in seen_client_keys and not is_valid_mac(cid)
    }
    for extra_ip in sorted(extra_ips):
        if extra_ip in ("127.0.0.1", "::1", "0.0.0.0", "::", "localhost"):
            continue
        built_extra = _build_device_dict(
            device_key=extra_ip.lower(),
            has_mac=False,
            mac_str=None,
            ip_entries=[{"ip": extra_ip, "lastSeen": now}],
            vendor="",
            interface=None,
            first_seen=0,
            base_last_query=0,
            total_all_time=0,
        )
        if built_extra is not None:
            unified.append(built_extra)

    unified.sort(
        key=lambda d: (
            1 if d["internet_blocked"] else 0,
            int(d["queries_24h"]),
            int(d["last_query"] or 0),
        ),
        reverse=True,
    )
    return unified


def build_device_insights(
    *,
    device: dict[str, Any],
    device_queries: list[dict[str, Any]],
    global_blocked_services: list[str],
) -> dict[str, Any]:
    """Build deep parental & internet usage intelligence for a single network device."""
    now = int(time.time())
    current_hour_epoch = (now // 3600) * 3600
    start_hour_epoch = current_hour_epoch - (23 * 3600)

    hourly_buckets: dict[int, dict[str, Any]] = {}
    for step in range(24):
        h_ts = start_hour_epoch + (step * 3600)
        dt = datetime.fromtimestamp(h_ts)
        hourly_buckets[h_ts] = {
            "timestamp": h_ts,
            "hour_label": dt.strftime("%H:00"),
            "allowed": 0,
            "blocked": 0,
            "total": 0,
        }

    category_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"queries": 0, "allowed": 0, "blocked": 0}
    )
    service_stats: dict[str, dict[str, Any]] = {}
    visited_roots: dict[str, dict[str, Any]] = {}
    blocked_roots: dict[str, dict[str, Any]] = {}
    recent_queries: list[dict[str, Any]] = []

    total_queries = 0
    blocked_queries = 0
    late_night_queries = 0
    ddr_probe_queries = 0
    regular_queries = 0
    active_hours: set[int] = set()

    effective_blocked_svcs = set(device.get("blocked_services") or []) | set(
        global_blocked_services
    )

    sorted_queries = sorted(
        device_queries,
        key=lambda item: float(item.get("time") or 0),
        reverse=True,
    )

    for q in sorted_queries:
        fqdn = str(q.get("domain") or "").strip().lower()
        if not fqdn:
            continue
        if fqdn.rstrip(".") in DDR_BYPASS_PROBE_DOMAINS:
            ddr_probe_queries += 1
        elif not fqdn.endswith(".arpa"):
            regular_queries += 1

        q_time = float(q.get("time") or 0)
        q_ts = int(q_time)
        status = str(q.get("status") or "UNKNOWN")
        blocked = is_query_blocked(status)
        info = classify_domain(fqdn)
        svc_id = info["service_id"]
        svc_name = str(info["service_name"] or info["root_domain"])
        category = str(info["category"] or "General Web")
        root_domain = str(info["root_domain"] or fqdn)

        total_queries += 1
        if blocked:
            blocked_queries += 1

        local_dt = datetime.fromtimestamp(q_ts) if q_ts > 0 else None
        if local_dt is not None:
            if local_dt.hour >= 22 or local_dt.hour < 6:
                late_night_queries += 1
            hour_slot = (q_ts // 3600) * 3600
            active_hours.add(hour_slot)
            if hour_slot in hourly_buckets:
                hourly_buckets[hour_slot]["total"] += 1
                if blocked:
                    hourly_buckets[hour_slot]["blocked"] += 1
                else:
                    hourly_buckets[hour_slot]["allowed"] += 1

        cat_entry = category_stats[category]
        cat_entry["queries"] += 1
        if blocked:
            cat_entry["blocked"] += 1
        else:
            cat_entry["allowed"] += 1

        if svc_id is not None or category != "General Web":
            s_entry = service_stats.get(svc_name)
            if s_entry is None:
                s_entry = {
                    "service_id": svc_id,
                    "service_name": svc_name,
                    "category": category,
                    "queries": 0,
                    "allowed": 0,
                    "blocked": 0,
                    "last_seen": q_ts,
                    "is_blocked_policy": bool(svc_id and svc_id in effective_blocked_svcs),
                }
                service_stats[svc_name] = s_entry
            s_entry["queries"] += 1
            if blocked:
                s_entry["blocked"] += 1
            else:
                s_entry["allowed"] += 1
            if q_ts > s_entry["last_seen"]:
                s_entry["last_seen"] = q_ts

        target_map = blocked_roots if blocked else visited_roots
        r_entry = target_map.get(root_domain)
        if r_entry is None:
            r_entry = {
                "root_domain": root_domain,
                "sample_fqdn": fqdn,
                "service_id": svc_id,
                "service_name": svc_name
                if svc_id or category != "General Web"
                else None,
                "category": category,
                "count": 0,
                "last_seen": q_ts,
            }
            target_map[root_domain] = r_entry
        r_entry["count"] += 1
        if q_ts > r_entry["last_seen"]:
            r_entry["last_seen"] = q_ts

        if len(recent_queries) < 150:
            reply_obj = q.get("reply") or {}
            recent_queries.append(
                {
                    "id": q.get("id"),
                    "timestamp": q_time,
                    "domain": fqdn,
                    "root_domain": root_domain,
                    "query_type": q.get("type") or "A",
                    "status": status,
                    "is_blocked": blocked,
                    "service_id": svc_id,
                    "service_name": svc_name
                    if (svc_id or category != "General Web")
                    else None,
                    "category": category,
                    "reply_type": reply_obj.get("type"),
                }
            )

    if ddr_probe_queries >= 2 and regular_queries == 0:
        device = {**device, "dns_bypass_suspected": True}

    allowed_queries = max(0, total_queries - blocked_queries)
    categories_list = sorted(
        [
            {
                "category": cat,
                "queries": vals["queries"],
                "allowed": vals["allowed"],
                "blocked": vals["blocked"],
                "percentage": round((vals["queries"] / total_queries) * 100.0, 1)
                if total_queries > 0
                else 0.0,
            }
            for cat, vals in category_stats.items()
        ],
        key=lambda item: item["queries"],
        reverse=True,
    )

    services_list = sorted(
        service_stats.values(),
        key=lambda item: item["queries"],
        reverse=True,
    )[:20]

    top_visited = sorted(
        visited_roots.values(),
        key=lambda item: item["count"],
        reverse=True,
    )[:25]

    top_blocked = sorted(
        blocked_roots.values(),
        key=lambda item: item["count"],
        reverse=True,
    )[:25]

    service_controls = [
        {
            "id": svc.id,
            "name": svc.name,
            "category": svc.category,
            "description": svc.description,
            "recommended_for_kids": svc.recommended_for_kids,
            "blocked_on_device": svc.id in (device.get("blocked_services") or []),
            "blocked_globally": svc.id in global_blocked_services,
            "effective_blocked": svc.id in effective_blocked_svcs,
        }
        for svc in BLOCKABLE_SERVICES
    ]

    return {
        "device": device,
        "summary": {
            "total_queries": total_queries,
            "allowed_queries": allowed_queries,
            "blocked_queries": blocked_queries,
            "block_rate": round((blocked_queries / total_queries) * 100.0, 1)
            if total_queries > 0
            else 0.0,
            "unique_websites_visited": len(visited_roots),
            "unique_blocked_domains": len(blocked_roots),
            "active_hours_24h": len(active_hours),
            "late_night_queries": late_night_queries,
        },
        "hourly_timeline": [hourly_buckets[k] for k in sorted(hourly_buckets.keys())],
        "categories": categories_list,
        "services_used": services_list,
        "top_visited_domains": top_visited,
        "top_blocked_domains": top_blocked,
        "recent_queries": recent_queries,
        "service_controls": service_controls,
    }


def build_household_category_summary(
    queries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Aggregate household-wide DNS query distribution across service categories."""
    total = 0
    counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"queries": 0, "blocked": 0, "allowed": 0}
    )
    for q in queries:
        fqdn = str(q.get("domain") or "").strip()
        if not fqdn:
            continue
        total += 1
        blocked = is_query_blocked(q.get("status"))
        info = classify_domain(fqdn)
        cat = str(info["category"] or "General Web")
        counts[cat]["queries"] += 1
        if blocked:
            counts[cat]["blocked"] += 1
        else:
            counts[cat]["allowed"] += 1

    return sorted(
        [
            {
                "category": cat,
                "queries": vals["queries"],
                "allowed": vals["allowed"],
                "blocked": vals["blocked"],
                "percentage": round((vals["queries"] / total) * 100.0, 1)
                if total > 0
                else 0.0,
            }
            for cat, vals in counts.items()
        ],
        key=lambda item: item["queries"],
        reverse=True,
    )
