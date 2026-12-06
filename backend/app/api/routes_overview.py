"""Network-wide overview KPIs, 24h query timelines, and global DNS toggle endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import AppContainer, get_container, require_admin
from app.services.usage_analytics import (
    build_household_category_summary,
    correlate_devices,
)


router = APIRouter(prefix="/api/v1/overview", tags=["overview"])


class GlobalBlockingToggleRequest(BaseModel):
    enabled: bool
    timer_seconds: int | None = None


@router.get("")
def get_network_overview(
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    snapshot = container.pihole.fetch_parallel_snapshot(query_limit=1500)
    summary_queries = (snapshot["summary"] or {}).get("queries") or {}
    blocking_info = snapshot["blocking"] or {}
    raw_history = (snapshot["history"] or {}).get("history") or []
    queries = snapshot["queries"] or []
    domains = snapshot["domains"] or []
    groups = snapshot["groups"] or []

    global_blocked_services = container.policy_engine.get_global_blocked_services(
        domains=domains
    )

    devices = correlate_devices(
        network_devices=snapshot["devices"] or [],
        configured_clients=snapshot["clients"] or [],
        groups=groups,
        queries=queries,
        local_profiles=container.store.list_device_profiles(),
        timed_pauses=container.store.list_timed_pauses(),
        global_blocked_services=global_blocked_services,
    )

    timeline: list[dict[str, Any]] = []
    for item in raw_history:
        ts = int(float(item.get("timestamp") or 0))
        total = int(item.get("total") or 0)
        blocked = int(item.get("blocked") or 0)
        timeline.append(
            {
                "timestamp": ts,
                "label": datetime.fromtimestamp(ts).strftime("%H:%M") if ts > 0 else "",
                "total": total,
                "blocked": blocked,
                "allowed": max(0, total - blocked),
            }
        )

    active_count = sum(1 for d in devices if d["online_status"] == "active")
    blocked_or_paused = sum(1 for d in devices if d["internet_blocked"])
    restricted_count = sum(
        1
        for d in devices
        if d["access_state"] in ("blocked", "paused", "restricted")
        or len(d.get("effective_blocked_services") or []) > 0
    )

    return {
        "pihole": {
            "connected": True,
            "demo_mode": container.is_demo_mode,
            "base_url": container.pihole.base_url,
            "blocking": blocking_info.get("blocking", "enabled"),
            "timer": blocking_info.get("timer"),
        },
        "kpis": {
            "total_devices": len(devices),
            "active_devices": active_count,
            "blocked_or_paused_devices": blocked_or_paused,
            "restricted_devices": restricted_count,
            "queries_24h": int(summary_queries.get("total") or 0),
            "blocked_queries_24h": int(summary_queries.get("blocked") or 0),
            "percent_blocked": round(
                float(summary_queries.get("percent_blocked") or 0.0), 1
            ),
            "unique_domains": int(summary_queries.get("unique_domains") or 0),
            "queries_per_second": round(
                float(summary_queries.get("frequency") or 0.0), 2
            ),
        },
        "timeline": timeline,
        "categories": build_household_category_summary(queries),
        "devices_highlight": devices[:8],
        "global_blocked_services": global_blocked_services,
    }


@router.post("/pihole-blocking")
def toggle_global_pihole_blocking(
    payload: GlobalBlockingToggleRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return container.pihole.set_blocking_status(
        enabled=payload.enabled,
        timer_seconds=payload.timer_seconds,
    )
