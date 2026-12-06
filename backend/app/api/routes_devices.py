"""Device inventory, profile tagging, and deep per-device internet usage insights."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import AppContainer, get_container, require_admin
from app.services.usage_analytics import build_device_insights, correlate_devices


router = APIRouter(prefix="/api/v1/devices", tags=["devices"])


class UpdateDeviceProfileRequest(BaseModel):
    display_name: str = Field(default="", max_length=80)
    profile_tag: str = Field(default="Unassigned", max_length=40)
    device_type: str = Field(default="device", max_length=32)
    owner_name: str = Field(default="", max_length=60)
    notes: str = Field(default="", max_length=240)


@router.get("")
def list_devices(
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    container.pihole.authenticate(force=False)
    day_ago = time.time() - 86400

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_net = pool.submit(container.pihole.get_network_devices)
        f_cli = pool.submit(container.pihole.get_clients)
        f_grp = pool.submit(container.pihole.get_groups)
        f_dom = pool.submit(container.pihole.get_domains, "deny", "regex")
        f_qry = pool.submit(
            container.pihole.get_queries,
            length=1500,
            from_ts=day_ago,
        )
        net_devices = f_net.result()
        clients = f_cli.result()
        groups = f_grp.result()
        domains = f_dom.result()
        queries = f_qry.result()

    global_blocked = container.policy_engine.get_global_blocked_services(
        domains=domains
    )
    devices = correlate_devices(
        network_devices=net_devices,
        configured_clients=clients,
        groups=groups,
        queries=queries,
        local_profiles=container.store.list_device_profiles(),
        timed_pauses=container.store.list_timed_pauses(),
        global_blocked_services=global_blocked,
    )
    profile_counts = dict(Counter(str(d["profile_tag"]) for d in devices))

    return {
        "devices": devices,
        "profile_counts": profile_counts,
        "global_blocked_services": global_blocked,
    }


@router.put("/{device_key}/profile")
def update_device_profile(
    device_key: str,
    payload: UpdateDeviceProfileRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    saved = container.store.upsert_device_profile(
        device_key=device_key,
        display_name=payload.display_name,
        profile_tag=payload.profile_tag,
        device_type=payload.device_type,
        owner_name=payload.owner_name,
        notes=payload.notes,
    )
    return {"profile": saved}


@router.get("/{device_key}/insights")
def get_device_usage_insights(
    device_key: str,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    norm_key = device_key.strip().lower()
    container.pihole.authenticate(force=False)
    day_ago = time.time() - 86400

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_net = pool.submit(container.pihole.get_network_devices)
        f_cli = pool.submit(container.pihole.get_clients)
        f_grp = pool.submit(container.pihole.get_groups)
        f_dom = pool.submit(container.pihole.get_domains, "deny", "regex")
        net_devices = f_net.result()
        clients = f_cli.result()
        groups = f_grp.result()
        domains = f_dom.result()

    global_blocked = container.policy_engine.get_global_blocked_services(
        domains=domains
    )
    inventory = correlate_devices(
        network_devices=net_devices,
        configured_clients=clients,
        groups=groups,
        queries=[],
        local_profiles=container.store.list_device_profiles(),
        timed_pauses=container.store.list_timed_pauses(),
        global_blocked_services=global_blocked,
    )

    target = next(
        (
            d
            for d in inventory
            if d["device_key"] == norm_key
            or (d.get("primary_ip") or "").lower() == norm_key
            or norm_key in [ip.lower() for ip in (d.get("all_ips") or [])]
        ),
        None,
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_key}' not found in Pi-hole network inventory.",
        )

    all_ips = list(target.get("all_ips") or [])
    if not all_ips and target.get("primary_ip"):
        all_ips = [str(target["primary_ip"])]

    device_queries: list[dict[str, Any]] = []
    if all_ips:
        with ThreadPoolExecutor(max_workers=min(4, len(all_ips))) as pool:
            futures = [
                pool.submit(
                    container.pihole.get_queries,
                    length=1200,
                    from_ts=day_ago,
                    client_ip=ip,
                )
                for ip in all_ips
            ]
            seen_ids: set[Any] = set()
            for fut in futures:
                for q in fut.result():
                    qid = q.get("id") or (q.get("time"), q.get("domain"))
                    if qid not in seen_ids:
                        seen_ids.add(qid)
                        device_queries.append(q)

    return build_device_insights(
        device=target,
        device_queries=device_queries,
        global_blocked_services=global_blocked,
    )
