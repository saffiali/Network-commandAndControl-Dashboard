"""Idempotent Parental Policy Engine backed by Pi-hole v6 Groups, Clients, and Domains."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import re
import threading
import time
from typing import Any

from app.core.logging import get_logger
from app.db.sqlite import LocalStore
from app.pihole.exceptions import PiHoleError
from app.services.service_catalog import (
    BLOCKABLE_SERVICES,
    SERVICE_BY_ID,
    ServiceDefinition,
    classify_domain,
)
from app.services.usage_analytics import (
    KILLSWITCH_GROUP_NAME,
    correlate_devices,
    sanitize_device_group_name,
)


logger = get_logger("app.services.policy_engine")

DEFAULT_GROUP_ID = 0
KILLSWITCH_REGEX = ".*"
NCC_COMMENT_PREFIX = "NCC Managed:"
NCC_TEMP_CLIENT_TAG = "[NCC-IP-Sync]"
DOMAIN_INPUT_RE = re.compile(
    r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$",
    re.IGNORECASE,
)


def normalize_custom_domain_input(
    raw_domain: str, include_subdomains: bool = True
) -> tuple[str, str, str]:
    """
    Accept pasted URLs, wildcards, or hostnames and return:
    (kind, compiled_pihole_domain, clean_display_domain)
    """
    cleaned = raw_domain.strip().lower()
    cleaned = re.sub(r"^[a-z][a-z0-9+.-]*://", "", cleaned)
    # Strip credentials, path, query string, fragment, and port
    if "@" in cleaned:
        cleaned = cleaned.rsplit("@", 1)[-1]
    for sep in ("/", "?", "#"):
        if sep in cleaned:
            cleaned = cleaned.split(sep, 1)[0]
    cleaned = cleaned.split(":", 1)[0].strip().rstrip(".")

    while cleaned.startswith("*.") or cleaned.startswith(".") or cleaned.startswith("*"):
        cleaned = cleaned.lstrip("*.")
        include_subdomains = True

    if cleaned.startswith("www.") and include_subdomains:
        cleaned = cleaned[4:]

    # Encode internationalized domain names safely to ASCII punycode
    try:
        cleaned = cleaned.encode("idna").decode("ascii")
    except UnicodeError:
        pass

    if not cleaned or not DOMAIN_INPUT_RE.match(cleaned):
        raise ValueError(
            f"Invalid website or domain '{raw_domain}'. Enter a domain such as youtube.com, poki.com, or paste a full URL."
        )

    if include_subdomains:
        escaped = re.escape(cleaned)
        return ("regex", f"(^|\\.){escaped}$", cleaned)
    return ("exact", cleaned, cleaned)


def compile_custom_domain_pattern(
    raw_domain: str, include_subdomains: bool = True
) -> tuple[str, str]:
    kind, compiled, _ = normalize_custom_domain_input(
        raw_domain, include_subdomains=include_subdomains
    )
    return (kind, compiled)


class ParentalPolicyEngine:
    """
    Synchronizes high-level parental controls cleanly into native Pi-hole v6 state:
    - Exclusive `[ncc_internet_blocked]` assignment during device pauses so Default Group 0
      allowlists cannot bypass internet pauses, restoring exact prior groups upon resume.
    - Dual MAC + active IP targeting for seamless operation across Wi-Fi range extenders.
    - Atomic batch service toggles (`ncc_svc_*`) and conflict-free custom website allow/deny rules.
    """

    def __init__(self, pihole: Any, store: LocalStore) -> None:
        self.pihole = pihole
        self.store = store
        self._mutation_lock = threading.RLock()

    # --- Internal Group & Rule Provisioning Helpers ---

    def _ensure_group(
        self,
        name: str,
        comment: str,
        existing_groups: list[dict[str, Any]] | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        groups = (
            existing_groups if existing_groups is not None else self.pihole.get_groups()
        )
        for g in groups:
            if str(g.get("name")) == name:
                return int(g["id"]), groups

        self.pihole.create_group(name=name, comment=comment, enabled=True)
        refreshed = self.pihole.get_groups()
        for g in refreshed:
            if str(g.get("name")) == name:
                logger.info(
                    "Provisioned managed Pi-hole v6 group",
                    extra={"context": {"group": name, "id": g["id"]}},
                )
                return int(g["id"]), refreshed
        raise PiHoleError(f"Failed to verify creation of Pi-hole group '{name}'")

    def _ensure_killswitch_group_and_rule(
        self,
        groups: list[dict[str, Any]] | None = None,
        domains: list[dict[str, Any]] | None = None,
    ) -> int:
        gid, _ = self._ensure_group(
            KILLSWITCH_GROUP_NAME,
            f"{NCC_COMMENT_PREFIX} Full Device Internet Kill-Switch",
            existing_groups=groups,
        )
        all_domains = (
            domains
            if domains is not None
            else self.pihole.get_domains("deny", "regex")
        )
        existing_rule = next(
            (
                d
                for d in all_domains
                if d.get("type") == "deny"
                and d.get("kind") == "regex"
                and d.get("domain") == KILLSWITCH_REGEX
            ),
            None,
        )
        if existing_rule is None:
            self.pihole.add_domains(
                "deny",
                "regex",
                KILLSWITCH_REGEX,
                groups=[gid],
                comment=f"{NCC_COMMENT_PREFIX} Catch-all DNS block for paused/blocked devices",
                enabled=True,
            )
        else:
            rule_groups = {int(x) for x in (existing_rule.get("groups") or [])}
            rule_groups.discard(DEFAULT_GROUP_ID)
            if gid not in rule_groups or not existing_rule.get("enabled", True):
                rule_groups.add(gid)
                self.pihole.update_domain(
                    "deny",
                    "regex",
                    KILLSWITCH_REGEX,
                    groups=sorted(rule_groups),
                    comment=str(
                        existing_rule.get("comment")
                        or f"{NCC_COMMENT_PREFIX} Catch-all DNS block for paused/blocked devices"
                    ),
                    enabled=True,
                )
        return gid

    def _ensure_service_group_and_rules(
        self,
        service: ServiceDefinition,
        *,
        include_global_default: bool | None = None,
        groups: list[dict[str, Any]] | None = None,
        domains: list[dict[str, Any]] | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        gid, updated_groups = self._ensure_group(
            service.group_name,
            f"{NCC_COMMENT_PREFIX} Service Block - {service.name}",
            existing_groups=groups,
        )
        deny_regex_domains = [
            d
            for d in (
                domains
                if domains is not None
                else self.pihole.get_domains("deny", "regex")
            )
            if d.get("type") == "deny" and d.get("kind") == "regex"
        ]
        by_pattern = {str(d.get("domain")): d for d in deny_regex_domains}
        patterns = service.compiled_pihole_regexes()

        missing_patterns: list[str] = []
        target_initial_groups = [gid]
        if include_global_default:
            target_initial_groups.append(DEFAULT_GROUP_ID)

        for pat in patterns:
            existing = by_pattern.get(pat)
            if existing is None:
                missing_patterns.append(pat)
            else:
                cur_groups = {int(x) for x in (existing.get("groups") or [])}
                desired = set(cur_groups)
                desired.add(gid)
                if include_global_default is True:
                    desired.add(DEFAULT_GROUP_ID)
                elif include_global_default is False:
                    desired.discard(DEFAULT_GROUP_ID)

                if desired != cur_groups or not existing.get("enabled", True):
                    self.pihole.update_domain(
                        "deny",
                        "regex",
                        pat,
                        groups=sorted(desired),
                        comment=str(
                            existing.get("comment")
                            or f"{NCC_COMMENT_PREFIX} {service.name}"
                        ),
                        enabled=True,
                    )

        if missing_patterns:
            self.pihole.add_domains(
                "deny",
                "regex",
                missing_patterns,
                groups=sorted(set(target_initial_groups)),
                comment=f"{NCC_COMMENT_PREFIX} {service.name}",
                enabled=True,
            )

        return gid, updated_groups

    def _resolve_device_record(
        self, device_key: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        norm_key = device_key.strip().lower()
        net_devices = self.pihole.get_network_devices()
        clients = self.pihole.get_clients()
        groups = self.pihole.get_groups()
        profiles = self.store.list_device_profiles()
        pauses = self.store.list_timed_pauses()

        inventory = correlate_devices(
            network_devices=net_devices,
            configured_clients=clients,
            groups=groups,
            queries=[],
            local_profiles=profiles,
            timed_pauses=pauses,
        )
        for dev in inventory:
            if (
                dev["device_key"] == norm_key
                or (dev.get("primary_ip") or "").lower() == norm_key
                or norm_key in [ip.lower() for ip in (dev.get("all_ips") or [])]
            ):
                return dev, clients, groups

        is_mac = bool(re.match(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", norm_key))
        fallback_dev = {
            "device_key": norm_key,
            "client_identifier": norm_key,
            "display_name": norm_key,
            "primary_ip": None if is_mac else norm_key,
            "active_ips": [] if is_mac else [norm_key],
            "all_ips": [] if is_mac else [norm_key],
            "mac_address": norm_key if is_mac else None,
            "group_ids": [DEFAULT_GROUP_ID],
            "is_configured_client": False,
        }
        return fallback_dev, clients, groups

    @staticmethod
    def _collect_device_client_targets(dev: dict[str, Any]) -> list[str]:
        targets: list[str] = []
        seen: set[str] = set()

        mac = str(dev.get("mac_address") or "").strip()
        if mac and mac.lower() not in seen:
            targets.append(mac)
            seen.add(mac.lower())

        for ip in dev.get("active_ips") or []:
            ip_s = str(ip).strip()
            if ip_s and ip_s.lower() not in seen:
                targets.append(ip_s)
                seen.add(ip_s.lower())

        primary_ip = str(dev.get("primary_ip") or "").strip()
        if primary_ip and primary_ip.lower() not in seen:
            targets.append(primary_ip)
            seen.add(primary_ip.lower())

        if not targets:
            cid = str(
                dev.get("client_identifier") or dev.get("device_key") or ""
            ).strip()
            if cid:
                targets.append(cid)

        return targets

    def _sync_device_policy_groups(
        self,
        *,
        dev: dict[str, Any],
        desired_groups: set[int],
        include_default_group: bool,
        existing_clients: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        final_groups = sorted(
            (desired_groups | {DEFAULT_GROUP_ID})
            if include_default_group
            else desired_groups
        )
        by_norm = {
            str(c.get("client") or "").strip().lower(): c for c in existing_clients
        }
        targets = self._collect_device_client_targets(dev)
        display_name = str(dev.get("display_name") or dev.get("device_key") or "")
        synced_meta: list[dict[str, Any]] = []

        for idx, target_id in enumerate(targets):
            norm = target_id.lower()
            existing = by_norm.get(norm)
            is_secondary_ip = idx > 0 and dev.get("mac_address") is not None

            if existing is None:
                if final_groups == [DEFAULT_GROUP_ID]:
                    continue
                comment = (
                    f"{display_name} {NCC_TEMP_CLIENT_TAG}".strip()
                    if is_secondary_ip
                    else display_name
                )
                self.pihole.create_client(
                    client_identifier=target_id,
                    groups=final_groups,
                    comment=comment,
                )
                synced_meta.append(
                    {
                        "client": target_id,
                        "existed": False,
                        "prev_groups": [DEFAULT_GROUP_ID],
                    }
                )
            else:
                actual_id = str(existing.get("client"))
                prev_comment = str(existing.get("comment") or "")
                prev_groups = [
                    int(g) for g in (existing.get("groups") or [DEFAULT_GROUP_ID])
                ]
                synced_meta.append(
                    {
                        "client": actual_id,
                        "existed": True,
                        "prev_groups": prev_groups,
                    }
                )
                if (
                    final_groups == [DEFAULT_GROUP_ID]
                    and NCC_TEMP_CLIENT_TAG in prev_comment
                ):
                    self.pihole.delete_client(actual_id)
                else:
                    self.pihole.update_client(
                        client_identifier=actual_id,
                        groups=final_groups,
                        comment=prev_comment or display_name,
                    )

        return synced_meta

    # --- Public Internet Pause / Kill-Switch Actions ---

    def set_device_internet_block(
        self,
        *,
        device_key: str,
        blocked: bool,
        duration_minutes: int | None = None,
        until_tomorrow_morning: bool = False,
        reason: str = "",
    ) -> dict[str, Any]:
        with self._mutation_lock:
            dev, clients, groups = self._resolve_device_record(device_key)
            return self._apply_internet_block_to_resolved_device(
                dev=dev,
                clients=clients,
                groups=groups,
                blocked=blocked,
                duration_minutes=duration_minutes,
                until_tomorrow_morning=until_tomorrow_morning,
                reason=reason,
            )

    def _apply_internet_block_to_resolved_device(
        self,
        *,
        dev: dict[str, Any],
        clients: list[dict[str, Any]],
        groups: list[dict[str, Any]],
        blocked: bool,
        duration_minutes: int | None = None,
        until_tomorrow_morning: bool = False,
        reason: str = "",
    ) -> dict[str, Any]:
        canonical_key = str(dev["device_key"])
        client_id = str(dev["client_identifier"])
        ks_gid = self._ensure_killswitch_group_and_rule(groups=groups)

        if blocked:
            existing_pause = self.store.get_timed_pause(canonical_key)
            if existing_pause and existing_pause.get("previous_groups_json"):
                prev_groups = [
                    int(g)
                    for g in json.loads(str(existing_pause["previous_groups_json"]))
                    if int(g) != ks_gid
                ] or [DEFAULT_GROUP_ID]
            else:
                prev_groups = [
                    int(g)
                    for g in (dev.get("group_ids") or [DEFAULT_GROUP_ID])
                    if int(g) != ks_gid
                ] or [DEFAULT_GROUP_ID]

            synced_clients = self._sync_device_policy_groups(
                dev=dev,
                desired_groups={ks_gid},
                include_default_group=False,
                existing_clients=clients,
            )

            paused_until: int | None = None
            now = int(time.time())
            if until_tomorrow_morning:
                tomorrow_7am = (
                    datetime.now().replace(hour=7, minute=0, second=0, microsecond=0)
                    + timedelta(days=1)
                )
                paused_until = int(tomorrow_7am.timestamp())
            elif duration_minutes and duration_minutes > 0:
                paused_until = now + (int(duration_minutes) * 60)

            self.store.set_timed_pause(
                device_key=canonical_key,
                client_identifier=client_id,
                paused_until=paused_until,
                reason=reason
                or ("Timed Pause" if paused_until else "Blocked by Admin"),
                previous_groups=prev_groups,
                synced_clients=synced_clients,
            )
            logger.info(
                "Applied exclusive device internet block across MAC/IP targets",
                extra={
                    "context": {
                        "device_key": canonical_key,
                        "targets": [s["client"] for s in synced_clients],
                        "paused_until": paused_until,
                    }
                },
            )
            return {
                "device_key": canonical_key,
                "client_identifier": client_id,
                "internet_blocked": True,
                "paused_until": paused_until,
                "dns_bypass_suspected": bool(dev.get("dns_bypass_suspected")),
            }

        pause_row = self.store.get_timed_pause(canonical_key)
        restored_groups: set[int] = {DEFAULT_GROUP_ID}
        extra_saved_targets: list[dict[str, Any]] = []
        if pause_row:
            try:
                saved_prev = json.loads(
                    str(pause_row.get("previous_groups_json") or "[0]")
                )
                restored_groups.update(int(g) for g in saved_prev if int(g) != ks_gid)
            except (ValueError, TypeError):
                pass
            try:
                extra_saved_targets = json.loads(
                    str(pause_row.get("synced_clients_json") or "[]")
                )
            except (ValueError, TypeError):
                pass
        else:
            restored_groups.update(
                int(g)
                for g in (dev.get("group_ids") or [DEFAULT_GROUP_ID])
                if int(g) != ks_gid
            )

        self._sync_device_policy_groups(
            dev=dev,
            desired_groups=restored_groups,
            include_default_group=True,
            existing_clients=clients,
        )

        by_norm = {str(c.get("client") or "").strip().lower(): c for c in clients}
        current_target_norms = {
            t.lower() for t in self._collect_device_client_targets(dev)
        }
        for item in extra_saved_targets:
            cid = str(item.get("client") or "").strip()
            if not cid or cid.lower() in current_target_norms:
                continue
            existing = by_norm.get(cid.lower())
            if existing is None:
                continue
            if not item.get("existed", True) and restored_groups == {DEFAULT_GROUP_ID}:
                self.pihole.delete_client(str(existing.get("client")))
            else:
                self.pihole.update_client(
                    client_identifier=str(existing.get("client")),
                    groups=sorted(restored_groups),
                    comment=str(existing.get("comment") or ""),
                )

        self.store.remove_timed_pause(canonical_key)
        logger.info(
            "Resumed device internet access",
            extra={
                "context": {
                    "device_key": canonical_key,
                    "restored_groups": sorted(restored_groups),
                }
            },
        )
        return {
            "device_key": canonical_key,
            "client_identifier": client_id,
            "internet_blocked": False,
            "paused_until": None,
        }

    def set_bulk_internet_block(
        self,
        *,
        scope: str,
        blocked: bool,
        profile_tag: str | None = None,
        device_keys: list[str] | None = None,
        duration_minutes: int | None = None,
        until_tomorrow_morning: bool = False,
        reason: str = "",
    ) -> dict[str, Any]:
        """Pause or resume internet across an entire profile (e.g. Kids) or all currently paused devices."""
        with self._mutation_lock:
            net_devices = self.pihole.get_network_devices()
            clients = self.pihole.get_clients()
            groups = self.pihole.get_groups()
            inventory = correlate_devices(
                network_devices=net_devices,
                configured_clients=clients,
                groups=groups,
                queries=[],
                local_profiles=self.store.list_device_profiles(),
                timed_pauses=self.store.list_timed_pauses(),
            )

            targets: list[dict[str, Any]] = []
            if scope == "all_paused":
                targets = [d for d in inventory if d.get("internet_blocked")]
            elif scope == "profile" and profile_tag:
                wanted_tag = profile_tag.strip().lower()
                targets = [
                    d
                    for d in inventory
                    if str(d.get("profile_tag") or "").lower() == wanted_tag
                ]
            elif scope == "devices" and device_keys:
                wanted = {k.strip().lower() for k in device_keys if k.strip()}
                targets = [
                    d
                    for d in inventory
                    if d["device_key"] in wanted
                    or (d.get("primary_ip") or "").lower() in wanted
                ]

            if targets:
                self._ensure_killswitch_group_and_rule(groups=groups)
                groups = self.pihole.get_groups()

            updated: list[str] = []
            for dev in targets:
                clients = self.pihole.get_clients()
                self._apply_internet_block_to_resolved_device(
                    dev=dev,
                    clients=clients,
                    groups=groups,
                    blocked=blocked,
                    duration_minutes=duration_minutes,
                    until_tomorrow_morning=until_tomorrow_morning,
                    reason=reason,
                )
                updated.append(str(dev["device_key"]))

            return {
                "scope": scope,
                "blocked": blocked,
                "updated_devices": updated,
                "count": len(updated),
            }

    def process_expired_pauses(self) -> int:
        expired = self.store.list_expired_pauses()
        if not expired or not self.pihole.has_password:
            return 0

        resumed_count = 0
        for row in expired:
            dev_key = str(row["device_key"])
            try:
                self.set_device_internet_block(device_key=dev_key, blocked=False)
                resumed_count += 1
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Deferred auto-resume for expired timed pause",
                    extra={"context": {"device_key": dev_key, "error": str(exc)}},
                )
        return resumed_count

    # --- 1-Click Service Policies (Single & Atomic Batch) ---

    def get_global_blocked_services(
        self, domains: list[dict[str, Any]] | None = None
    ) -> list[str]:
        all_domains = (
            domains
            if domains is not None
            else self.pihole.get_domains("deny", "regex")
        )
        by_pattern = {
            str(d.get("domain")): d
            for d in all_domains
            if d.get("type") == "deny"
            and d.get("kind") == "regex"
            and d.get("enabled", True)
        }
        globally_blocked: list[str] = []
        for svc in BLOCKABLE_SERVICES:
            pats = svc.compiled_pihole_regexes()
            if pats and all(
                DEFAULT_GROUP_ID in (by_pattern.get(p, {}).get("groups") or [])
                for p in pats
            ):
                globally_blocked.append(svc.id)
        return globally_blocked

    def detect_default_whitelist_conflicts(
        self, domains: list[dict[str, Any]] | None = None
    ) -> list[dict[str, Any]]:
        """
        Identify Default Group (0) allowlist entries that match domains inside blockable
        parental services (since Pi-hole allowlists override per-device service denylists).
        """
        all_domains = domains if domains is not None else self.pihole.get_domains("allow")
        conflicts: list[dict[str, Any]] = []
        for d in all_domains:
            if d.get("type") != "allow" or not d.get("enabled", True):
                continue
            gids = [int(x) for x in (d.get("groups") or [])]
            if DEFAULT_GROUP_ID not in gids:
                continue
            dom_str = str(d.get("domain") or "").strip().lower()
            kind = str(d.get("kind") or "exact")
            probe = dom_str
            if kind == "regex":
                # Extract recognizable domain token from simple regexes like (\.|^)googlevideo\.com$
                cleaned = re.sub(r"[^a-z0-9.-]+", " ", dom_str.replace("\\.", "."))
                tokens = [t.strip(".") for t in cleaned.split() if "." in t]
                probe = tokens[0] if tokens else ""
            if not probe:
                continue
            info = classify_domain(probe)
            if info["service_id"]:
                svc = SERVICE_BY_ID[info["service_id"]]
                conflicts.append(
                    {
                        "id": d.get("id"),
                        "domain": str(d.get("domain")),
                        "kind": kind,
                        "service_id": svc.id,
                        "service_name": svc.name,
                    }
                )
        return conflicts

    def _update_paused_saved_groups_if_needed(
        self,
        device_key: str,
        add_gids: set[int],
        remove_gids: set[int],
    ) -> bool:
        pause_row = self.store.get_timed_pause(device_key)
        if not pause_row:
            return False
        try:
            prev = set(
                int(x)
                for x in json.loads(str(pause_row.get("previous_groups_json") or "[0]"))
            )
        except (ValueError, TypeError):
            prev = {DEFAULT_GROUP_ID}
        prev |= add_gids
        prev -= remove_gids
        prev.add(DEFAULT_GROUP_ID)
        try:
            synced = json.loads(str(pause_row.get("synced_clients_json") or "[]"))
        except (ValueError, TypeError):
            synced = []
        self.store.set_timed_pause(
            device_key=device_key,
            client_identifier=str(pause_row["client_identifier"]),
            paused_until=pause_row.get("paused_until"),
            reason=str(pause_row.get("reason") or ""),
            previous_groups=sorted(prev),
            synced_clients=synced,
        )
        return True

    def set_service_policy(
        self,
        *,
        service_id: str,
        blocked: bool,
        scope: str = "device",
        device_keys: list[str] | None = None,
        profile_tag: str | None = None,
    ) -> dict[str, Any]:
        return self.set_service_policy_batch(
            service_ids=[service_id],
            blocked=blocked,
            scope=scope,
            device_keys=device_keys,
            profile_tag=profile_tag,
        )

    def set_service_policy_batch(
        self,
        *,
        service_ids: list[str],
        blocked: bool,
        scope: str = "device",
        device_keys: list[str] | None = None,
        profile_tag: str | None = None,
    ) -> dict[str, Any]:
        """Atomically toggle one or multiple 1-click services in a single pass."""
        services: list[ServiceDefinition] = []
        for sid in service_ids:
            if sid not in SERVICE_BY_ID:
                raise ValueError(f"Unknown service_id '{sid}'")
            services.append(SERVICE_BY_ID[sid])
        if not services:
            raise ValueError("At least one service_id is required")

        with self._mutation_lock:
            groups = self.pihole.get_groups()
            domains = self.pihole.get_domains("deny", "regex")

            if scope == "global":
                for svc in services:
                    if not blocked:
                        # Avoid provisioning unused groups if not present globally
                        existing_group = next(
                            (g for g in groups if str(g.get("name")) == svc.group_name),
                            None,
                        )
                        pats = set(svc.compiled_pihole_regexes())
                        matching_doms = [
                            d for d in domains if str(d.get("domain")) in pats
                        ]
                        if existing_group is None and not matching_doms:
                            continue
                    _, groups = self._ensure_service_group_and_rules(
                        svc,
                        include_global_default=blocked,
                        groups=groups,
                        domains=domains,
                    )
                return {
                    "service_ids": [s.id for s in services],
                    "service_id": services[0].id,
                    "scope": "global",
                    "blocked": blocked,
                    "updated_devices": [],
                }

            svc_gids: set[int] = set()
            for svc in services:
                if not blocked:
                    existing_group = next(
                        (g for g in groups if str(g.get("name")) == svc.group_name),
                        None,
                    )
                    if existing_group is not None:
                        svc_gids.add(int(existing_group["id"]))
                    continue
                gid, groups = self._ensure_service_group_and_rules(
                    svc,
                    include_global_default=None,
                    groups=groups,
                    domains=domains,
                )
                svc_gids.add(gid)

            net_devices = self.pihole.get_network_devices()
            clients = self.pihole.get_clients()
            refreshed_groups = self.pihole.get_groups()
            inventory = correlate_devices(
                network_devices=net_devices,
                configured_clients=clients,
                groups=refreshed_groups,
                queries=[],
                local_profiles=self.store.list_device_profiles(),
                timed_pauses=self.store.list_timed_pauses(),
            )

            targets: list[dict[str, Any]] = []
            if scope == "profile" and profile_tag:
                wanted_tag = profile_tag.strip().lower()
                targets = [
                    d
                    for d in inventory
                    if str(d.get("profile_tag") or "").lower() == wanted_tag
                ]
            else:
                wanted_keys = {
                    k.strip().lower() for k in (device_keys or []) if k.strip()
                }
                for d in inventory:
                    if (
                        d["device_key"] in wanted_keys
                        or (d.get("primary_ip") or "").lower() in wanted_keys
                    ):
                        targets.append(d)

            updated_keys: list[str] = []
            add_set = svc_gids if blocked else set()
            rem_set = set() if blocked else svc_gids

            for dev in targets:
                dev_key = str(dev["device_key"])
                if dev.get("internet_blocked") and self._update_paused_saved_groups_if_needed(
                    dev_key, add_set, rem_set
                ):
                    updated_keys.append(dev_key)
                    continue

                cur_groups = {
                    int(g) for g in (dev.get("group_ids") or [DEFAULT_GROUP_ID])
                }
                cur_groups = (cur_groups | add_set) - rem_set
                self._sync_device_policy_groups(
                    dev=dev,
                    desired_groups=cur_groups,
                    include_default_group=True,
                    existing_clients=clients,
                )
                updated_keys.append(dev_key)

            return {
                "service_ids": [s.id for s in services],
                "service_id": services[0].id,
                "scope": scope,
                "blocked": blocked,
                "updated_devices": updated_keys,
            }

    # --- Custom Website Allow / Block Management ---

    def _strip_groups_from_opposite_rules(
        self,
        *,
        opposite_action: str,
        clean_label: str,
        compiled_domain: str,
        target_group_ids: set[int],
    ) -> None:
        """
        Ensure adding a Block ('deny') removes conflicting 'allow' rules for the same
        domain + target groups (and vice versa), preventing Pi-hole allow-over-deny deadlocks.
        """
        escaped = re.escape(clean_label)
        candidate_patterns = {
            compiled_domain,
            clean_label,
            f"www.{clean_label}",
            f"(^|\\.){escaped}$",
        }
        opposite_rules = self.pihole.get_domains(opposite_action)
        for rule in opposite_rules:
            r_dom = str(rule.get("domain") or "")
            r_kind = str(rule.get("kind") or "exact")
            if r_dom not in candidate_patterns:
                continue
            cur_groups = {int(x) for x in (rule.get("groups") or [])}
            overlap = cur_groups & target_group_ids
            if not overlap:
                continue
            remaining = cur_groups - target_group_ids
            if not remaining:
                self.pihole.delete_domain(opposite_action, r_kind, r_dom)
                self.store.delete_custom_domain_meta(
                    f"{opposite_action}:{r_kind}:{r_dom}"
                )
            else:
                self.pihole.update_domain(
                    opposite_action,
                    r_kind,
                    r_dom,
                    groups=sorted(remaining),
                    comment=str(rule.get("comment") or ""),
                    enabled=bool(rule.get("enabled", True)),
                )

    def add_custom_domain_rule(
        self,
        *,
        raw_domain: str,
        action: str = "deny",
        include_subdomains: bool = True,
        scope: str = "global",
        device_keys: list[str] | None = None,
        profile_tag: str | None = None,
        comment: str = "",
    ) -> dict[str, Any]:
        if action not in ("allow", "deny"):
            raise ValueError("action must be 'allow' or 'deny'")
        kind, compiled_domain, clean_label = normalize_custom_domain_input(
            raw_domain, include_subdomains=include_subdomains
        )

        with self._mutation_lock:
            groups = self.pihole.get_groups()
            target_group_ids: set[int] = set()
            scope_label = "Entire Network"

            if scope == "global" or (scope == "device" and not device_keys and not profile_tag):
                target_group_ids.add(DEFAULT_GROUP_ID)
            else:
                clients = self.pihole.get_clients()
                net_devices = self.pihole.get_network_devices()
                inventory = correlate_devices(
                    network_devices=net_devices,
                    configured_clients=clients,
                    groups=groups,
                    queries=[],
                    local_profiles=self.store.list_device_profiles(),
                    timed_pauses=self.store.list_timed_pauses(),
                )
                if scope == "profile" and profile_tag:
                    wanted_tag = profile_tag.strip().lower()
                    matched_devs = [
                        d
                        for d in inventory
                        if str(d.get("profile_tag") or "").lower() == wanted_tag
                    ]
                else:
                    wanted = {k.strip().lower() for k in (device_keys or []) if k.strip()}
                    matched_devs = [
                        d
                        for d in inventory
                        if d["device_key"] in wanted
                        or (d.get("primary_ip") or "").lower() in wanted
                    ]

                matched_names: list[str] = []
                for dev in matched_devs:
                    dev_group_name = sanitize_device_group_name(dev["device_key"])
                    dev_gid, groups = self._ensure_group(
                        dev_group_name,
                        f"{NCC_COMMENT_PREFIX} Custom Rules for {dev['display_name']}",
                        existing_groups=groups,
                    )
                    if dev.get("internet_blocked"):
                        self._update_paused_saved_groups_if_needed(
                            str(dev["device_key"]), {dev_gid}, set()
                        )
                    else:
                        cur_groups = {
                            int(g)
                            for g in (dev.get("group_ids") or [DEFAULT_GROUP_ID])
                        }
                        if dev_gid not in cur_groups:
                            cur_groups.add(dev_gid)
                            self._sync_device_policy_groups(
                                dev=dev,
                                desired_groups=cur_groups,
                                include_default_group=True,
                                existing_clients=clients,
                            )
                    target_group_ids.add(dev_gid)
                    matched_names.append(str(dev["display_name"]))

                if not target_group_ids:
                    raise ValueError(
                        "No matching target devices found for this rule scope."
                    )
                scope_label = (
                    f"{profile_tag} Profile ({len(matched_names)})"
                    if scope == "profile" and profile_tag
                    else ", ".join(matched_names)
                )

            # Remove conflicting opposite-action rule for the same target groups
            opposite_action = "allow" if action == "deny" else "deny"
            self._strip_groups_from_opposite_rules(
                opposite_action=opposite_action,
                clean_label=clean_label,
                compiled_domain=compiled_domain,
                target_group_ids=target_group_ids,
            )

            existing_rules = self.pihole.get_domains(action, kind)
            existing = next(
                (
                    r
                    for r in existing_rules
                    if r.get("domain") == compiled_domain
                    and r.get("type") == action
                    and r.get("kind") == kind
                ),
                None,
            )

            rule_comment = (
                comment.strip()
                or f"Custom {action} ({clean_label}) [{scope_label}]"
            )

            if existing is None:
                self.pihole.add_domains(
                    action,
                    kind,
                    compiled_domain,
                    groups=sorted(target_group_ids),
                    comment=rule_comment,
                    enabled=True,
                )
            else:
                merged_groups = (
                    {int(x) for x in (existing.get("groups") or [])} | target_group_ids
                )
                self.pihole.update_domain(
                    action,
                    kind,
                    compiled_domain,
                    groups=sorted(merged_groups),
                    comment=rule_comment,
                    enabled=True,
                )

            classified = classify_domain(clean_label)
            meta_key = f"{action}:{kind}:{compiled_domain}"
            self.store.save_custom_domain_meta(
                domain_key=meta_key,
                label=clean_label,
                category=str(classified["category"] or "Custom"),
                scope_label=scope_label,
            )

            return {
                "domain": compiled_domain,
                "display_domain": f"*.{clean_label}" if kind == "regex" else clean_label,
                "action": action,
                "kind": kind,
                "enabled": True,
                "scope_label": scope_label,
                "groups": sorted(target_group_ids),
            }

    def set_custom_domain_enabled(
        self,
        *,
        action: str,
        kind: str,
        domain: str,
        enabled: bool,
    ) -> dict[str, Any]:
        """Enable or temporarily pause an existing custom website rule without deleting it."""
        with self._mutation_lock:
            rules = self.pihole.get_domains(action, kind)
            existing = next(
                (
                    r
                    for r in rules
                    if r.get("domain") == domain
                    and r.get("type") == action
                    and r.get("kind") == kind
                ),
                None,
            )
            if existing is None:
                raise ValueError(f"Domain rule '{domain}' not found.")
            gids = [int(x) for x in (existing.get("groups") or [DEFAULT_GROUP_ID])]
            self.pihole.update_domain(
                action,
                kind,
                domain,
                groups=gids,
                comment=str(existing.get("comment") or ""),
                enabled=enabled,
            )
            return {"domain": domain, "action": action, "kind": kind, "enabled": enabled}

    def list_custom_domain_rules(
        self,
        *,
        domains: list[dict[str, Any]] | None = None,
        groups: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        all_domains = domains if domains is not None else self.pihole.get_domains()
        all_groups = groups if groups is not None else self.pihole.get_groups()
        group_map = {int(g["id"]): g for g in all_groups if "id" in g}
        meta_map = self.store.list_custom_domain_meta()

        internal_service_patterns = {
            pat for svc in BLOCKABLE_SERVICES for pat in svc.compiled_pihole_regexes()
        }
        internal_service_patterns.add(KILLSWITCH_REGEX)

        items: list[dict[str, Any]] = []
        for d in all_domains:
            dom_str = str(d.get("domain") or "")
            d_type = str(d.get("type") or "deny")
            d_kind = str(d.get("kind") or "exact")
            comment = str(d.get("comment") or "")

            if dom_str in internal_service_patterns and comment.startswith(
                NCC_COMMENT_PREFIX
            ):
                continue

            meta_key = f"{d_type}:{d_kind}:{dom_str}"
            meta = meta_map.get(meta_key) or {}

            raw_label = str(meta.get("label") or "")
            if raw_label:
                display_dom = (
                    f"*.{raw_label.lstrip('*.')}" if d_kind == "regex" else raw_label
                )
            elif (
                d_kind == "regex"
                and dom_str.startswith("(^|\\.)")
                and dom_str.endswith("$")
            ):
                inner = dom_str[6:-1].replace("\\.", ".")
                display_dom = f"*.{inner}"
            else:
                display_dom = dom_str

            gids = [int(x) for x in (d.get("groups") or [])]
            if DEFAULT_GROUP_ID in gids:
                scope_label = "Entire Network"
            elif meta.get("scope_label"):
                scope_label = str(meta["scope_label"])
            else:
                names = []
                for gid in gids:
                    g_obj = group_map.get(gid)
                    if g_obj:
                        g_comment = str(g_obj.get("comment") or "")
                        if "Custom Rules for " in g_comment:
                            names.append(g_comment.split("Custom Rules for ", 1)[1])
                        else:
                            names.append(str(g_obj.get("name")))
                scope_label = ", ".join(names) if names else "Unassigned"

            items.append(
                {
                    "id": d.get("id"),
                    "domain": dom_str,
                    "display_domain": display_dom,
                    "action": d_type,
                    "kind": d_kind,
                    "enabled": bool(d.get("enabled", True)),
                    "comment": comment,
                    "groups": gids,
                    "scope_label": scope_label,
                    "category": str(
                        meta.get("category")
                        or classify_domain(display_dom.lstrip("*."))["category"]
                        or "Custom"
                    ),
                    "date_added": d.get("date_added"),
                }
            )

        items.sort(key=lambda r: int(r.get("date_added") or 0), reverse=True)
        return items

    def delete_custom_domain_rule(
        self, *, action: str, kind: str, domain: str
    ) -> None:
        with self._mutation_lock:
            self.pihole.delete_domain(action, kind, domain)
            self.store.delete_custom_domain_meta(f"{action}:{kind}:{domain}")
