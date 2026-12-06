"""Live and historical filterable DNS query activity explorer."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import AppContainer, get_container, require_admin
from app.services.service_catalog import classify_domain
from app.services.usage_analytics import correlate_devices, is_query_blocked


router = APIRouter(prefix="/api/v1/queries", tags=["queries"])


@router.get("")
def explore_dns_queries(
    client_ip: str | None = Query(default=None),
    device_key: str | None = Query(default=None),
    domain: str | None = Query(default=None),
    category: str | None = Query(default=None),
    status_filter: Literal["all", "allowed", "blocked"] = Query(default="all"),
    limit: int = Query(default=300, ge=20, le=1500),
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    container.pihole.authenticate(force=False)
    domain_param = f"*{domain.strip()}*" if domain and domain.strip() else None

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_net = pool.submit(container.pihole.get_network_devices)
        f_cli = pool.submit(container.pihole.get_clients)
        f_grp = pool.submit(container.pihole.get_groups)
        net_devices = f_net.result()
        clients = f_cli.result()
        groups = f_grp.result()

    devices = correlate_devices(
        network_devices=net_devices,
        configured_clients=clients,
        groups=groups,
        queries=[],
        local_profiles=container.store.list_device_profiles(),
        timed_pauses=container.store.list_timed_pauses(),
    )
    ip_to_device: dict[str, dict[str, Any]] = {}
    for dev in devices:
        for ip in dev.get("all_ips") or []:
            ip_to_device[ip] = dev

    target_ips: list[str] | None = None
    if device_key and device_key.strip():
        norm_key = device_key.strip().lower()
        matched_dev = next(
            (
                d
                for d in devices
                if d["device_key"] == norm_key
                or (d.get("primary_ip") or "").lower() == norm_key
            ),
            None,
        )
        if matched_dev is not None:
            target_ips = list(matched_dev.get("all_ips") or [])
    elif client_ip and client_ip.strip():
        target_ips = [client_ip.strip()]

    raw_queries: list[dict[str, Any]] = []
    if target_ips and len(target_ips) == 1:
        raw_queries = container.pihole.get_queries(
            length=min(limit * 2, 1500),
            client_ip=target_ips[0],
            domain=domain_param,
        )
    elif target_ips and len(target_ips) > 1:
        with ThreadPoolExecutor(max_workers=min(4, len(target_ips))) as pool:
            futs = [
                pool.submit(
                    container.pihole.get_queries,
                    length=min(limit * 2, 1000),
                    client_ip=ip,
                    domain=domain_param,
                )
                for ip in target_ips
            ]
            seen_qids: set[Any] = set()
            for f in futs:
                for q in f.result():
                    qid = q.get("id") or (q.get("time"), q.get("domain"))
                    if qid not in seen_qids:
                        seen_qids.add(qid)
                        raw_queries.append(q)
        raw_queries.sort(key=lambda item: float(item.get("time") or 0), reverse=True)
    else:
        raw_queries = container.pihole.get_queries(
            length=min(limit * 2, 1500),
            domain=domain_param,
        )

    enriched: list[dict[str, Any]] = []
    wanted_category = (
        category.strip().lower() if category and category.strip() else None
    )

    for q in raw_queries:
        fqdn = str(q.get("domain") or "").strip().lower()
        if not fqdn:
            continue
        status_str = str(q.get("status") or "UNKNOWN")
        blocked = is_query_blocked(status_str)
        if status_filter == "blocked" and not blocked:
            continue
        if status_filter == "allowed" and blocked:
            continue

        info = classify_domain(fqdn)
        q_cat = str(info["category"] or "General Web")
        if wanted_category and q_cat.lower() != wanted_category:
            continue

        c_obj = q.get("client") or {}
        cip = str(c_obj.get("ip") or "")
        dev = ip_to_device.get(cip)
        reply_obj = q.get("reply") or {}

        enriched.append(
            {
                "id": q.get("id"),
                "timestamp": float(q.get("time") or 0),
                "domain": fqdn,
                "root_domain": info["root_domain"],
                "query_type": q.get("type") or "A",
                "status": status_str,
                "is_blocked": blocked,
                "service_id": info["service_id"],
                "service_name": info["service_name"]
                if (info["service_id"] or q_cat != "General Web")
                else None,
                "category": q_cat,
                "client_ip": cip,
                "client_hostname": c_obj.get("name"),
                "device_key": dev["device_key"] if dev else cip,
                "device_name": dev["display_name"]
                if dev
                else (c_obj.get("name") or cip),
                "profile_tag": dev["profile_tag"] if dev else "Unassigned",
                "reply_type": reply_obj.get("type"),
                "reply_ms": round(float(reply_obj.get("time") or 0.0) * 1000.0, 2),
            }
        )
        if len(enriched) >= limit:
            break

    allowed_cnt = sum(1 for item in enriched if not item["is_blocked"])
    blocked_cnt = len(enriched) - allowed_cnt
    unique_roots = len({item["root_domain"] for item in enriched})

    return {
        "queries": enriched,
        "count": len(enriched),
        "stats": {
            "allowed": allowed_cnt,
            "blocked": blocked_cnt,
            "unique_domains": unique_roots,
        },
    }
