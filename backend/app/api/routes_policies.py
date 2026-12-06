"""Parental policy mutation endpoints: device kill-switch, bulk pause, service presets, and custom rules."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import AppContainer, get_container, require_admin
from app.services.service_catalog import serialize_service_catalog
from app.services.usage_analytics import correlate_devices


router = APIRouter(prefix="/api/v1/policies", tags=["parental-policies"])


class DeviceInternetControlRequest(BaseModel):
    blocked: bool
    duration_minutes: int | None = Field(default=None, ge=1, le=10080)
    until_tomorrow_morning: bool = False
    reason: str = Field(default="", max_length=120)


class BulkInternetControlRequest(BaseModel):
    scope: Literal["profile", "devices", "all_paused"] = "profile"
    blocked: bool
    profile_tag: str | None = None
    device_keys: list[str] = Field(default_factory=list)
    duration_minutes: int | None = Field(default=None, ge=1, le=10080)
    until_tomorrow_morning: bool = False
    reason: str = Field(default="", max_length=120)


class ServicePolicyToggleRequest(BaseModel):
    service_id: str
    blocked: bool
    scope: Literal["device", "profile", "global"] = "device"
    device_keys: list[str] = Field(default_factory=list)
    profile_tag: str | None = None


class BatchServicePolicyRequest(BaseModel):
    service_ids: list[str] = Field(min_length=1)
    blocked: bool
    scope: Literal["device", "profile", "global"] = "device"
    device_keys: list[str] = Field(default_factory=list)
    profile_tag: str | None = None


class CustomDomainRuleRequest(BaseModel):
    domain: str = Field(min_length=3, max_length=512)
    action: Literal["deny", "allow"] = "deny"
    include_subdomains: bool = True
    scope: Literal["global", "device", "profile"] = "global"
    device_keys: list[str] = Field(default_factory=list)
    profile_tag: str | None = None
    comment: str = Field(default="", max_length=160)


class ToggleCustomDomainRequest(BaseModel):
    action: Literal["deny", "allow"]
    kind: Literal["exact", "regex"]
    domain: str
    enabled: bool


@router.get("/matrix")
def get_parental_policy_matrix(
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    container.pihole.authenticate(force=False)
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_net = pool.submit(container.pihole.get_network_devices)
        f_cli = pool.submit(container.pihole.get_clients)
        f_grp = pool.submit(container.pihole.get_groups)
        f_dom = pool.submit(container.pihole.get_domains)
        net_devices = f_net.result()
        clients = f_cli.result()
        groups = f_grp.result()
        domains = f_dom.result()

    global_blocked = container.policy_engine.get_global_blocked_services(
        domains=domains
    )
    devices = correlate_devices(
        network_devices=net_devices,
        configured_clients=clients,
        groups=groups,
        queries=[],
        local_profiles=container.store.list_device_profiles(),
        timed_pauses=container.store.list_timed_pauses(),
        global_blocked_services=global_blocked,
    )
    custom_rules = container.policy_engine.list_custom_domain_rules(
        domains=domains, groups=groups
    )
    whitelist_conflicts = container.policy_engine.detect_default_whitelist_conflicts(
        domains=domains
    )

    return {
        "services": serialize_service_catalog(),
        "global_blocked_services": global_blocked,
        "devices": devices,
        "custom_rules": custom_rules,
        "whitelist_conflicts": whitelist_conflicts,
    }


@router.post("/devices/{device_key}/internet")
def set_device_internet_access(
    device_key: str,
    payload: DeviceInternetControlRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return container.policy_engine.set_device_internet_block(
        device_key=device_key,
        blocked=payload.blocked,
        duration_minutes=payload.duration_minutes,
        until_tomorrow_morning=payload.until_tomorrow_morning,
        reason=payload.reason,
    )


@router.post("/bulk-internet")
def set_bulk_internet_access(
    payload: BulkInternetControlRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return container.policy_engine.set_bulk_internet_block(
        scope=payload.scope,
        blocked=payload.blocked,
        profile_tag=payload.profile_tag,
        device_keys=payload.device_keys,
        duration_minutes=payload.duration_minutes,
        until_tomorrow_morning=payload.until_tomorrow_morning,
        reason=payload.reason,
    )


@router.put("/services")
def update_service_policy(
    payload: ServicePolicyToggleRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return container.policy_engine.set_service_policy(
        service_id=payload.service_id,
        blocked=payload.blocked,
        scope=payload.scope,
        device_keys=payload.device_keys,
        profile_tag=payload.profile_tag,
    )


@router.post("/services/batch")
def update_service_policy_batch(
    payload: BatchServicePolicyRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return container.policy_engine.set_service_policy_batch(
        service_ids=payload.service_ids,
        blocked=payload.blocked,
        scope=payload.scope,
        device_keys=payload.device_keys,
        profile_tag=payload.profile_tag,
    )


@router.get("/domains")
def list_custom_domains(
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return {"rules": container.policy_engine.list_custom_domain_rules()}


@router.post("/domains")
def create_custom_domain(
    payload: CustomDomainRuleRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    created = container.policy_engine.add_custom_domain_rule(
        raw_domain=payload.domain,
        action=payload.action,
        include_subdomains=payload.include_subdomains,
        scope=payload.scope,
        device_keys=payload.device_keys,
        profile_tag=payload.profile_tag,
        comment=payload.comment,
    )
    return {"rule": created}


@router.patch("/domains/toggle")
def toggle_custom_domain(
    payload: ToggleCustomDomainRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return container.policy_engine.set_custom_domain_enabled(
        action=payload.action,
        kind=payload.kind,
        domain=payload.domain,
        enabled=payload.enabled,
    )


@router.delete("/domains")
def remove_custom_domain(
    action: Literal["deny", "allow"] = Query(...),
    kind: Literal["exact", "regex"] = Query(...),
    domain: str = Query(...),
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, bool]:
    container.policy_engine.delete_custom_domain_rule(
        action=action, kind=kind, domain=domain
    )
    return {"deleted": True}
