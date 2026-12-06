"""Stateful in-memory Pi-hole v6 sandbox adapter for offline evaluation and testing."""

from __future__ import annotations

import re
import threading
import time
from typing import Any


class DemoPiHoleClient:
    """
    Drop-in stateful simulator of the Pi-hole v6 FTL REST API.
    Generates synthetic household telemetry with zero real network identifiers,
    allowing users and automated tests to exercise every parental control feature offline.
    """

    is_demo: bool = True

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._blocking_enabled = True
        self._blocking_timer: int | None = None
        self._next_group_id = 3
        self._next_client_id = 10
        self._next_domain_id = 10

        now = int(time.time())
        self._groups: list[dict[str, Any]] = [
            {
                "id": 0,
                "name": "Default",
                "comment": "The default group",
                "enabled": True,
                "date_added": now - 604800,
                "date_modified": now - 604800,
            },
            {
                "id": 1,
                "name": "ncc_svc_adult_nsfw",
                "comment": "NCC Managed: Service Block - Adult & NSFW Content",
                "enabled": True,
                "date_added": now - 172800,
                "date_modified": now - 172800,
            },
            {
                "id": 2,
                "name": "ncc_svc_tiktok",
                "comment": "NCC Managed: Service Block - TikTok",
                "enabled": True,
                "date_added": now - 86400,
                "date_modified": now - 86400,
            },
        ]

        self._devices: list[dict[str, Any]] = [
            {
                "id": 1,
                "hwaddr": "aa:bb:cc:10:01:01",
                "interface": "eth0",
                "firstSeen": now - 604800,
                "lastQuery": now - 25,
                "numQueries": 14820,
                "macVendor": "Apple, Inc.",
                "ips": [
                    {
                        "ip": "192.168.10.21",
                        "name": "kids-ipad.home",
                        "lastSeen": now - 25,
                        "nameUpdated": now - 3600,
                    }
                ],
            },
            {
                "id": 2,
                "hwaddr": "aa:bb:cc:10:02:02",
                "interface": "eth0",
                "firstSeen": now - 604800,
                "lastQuery": now - 40,
                "numQueries": 19450,
                "macVendor": "Samsung Electronics",
                "ips": [
                    {
                        "ip": "192.168.10.22",
                        "name": "teen-galaxy.home",
                        "lastSeen": now - 40,
                        "nameUpdated": now - 3600,
                    }
                ],
            },
            {
                "id": 3,
                "hwaddr": "aa:bb:cc:10:03:03",
                "interface": "eth0",
                "firstSeen": now - 604800,
                "lastQuery": now - 15,
                "numQueries": 28300,
                "macVendor": "Apple, Inc.",
                "ips": [
                    {
                        "ip": "192.168.10.10",
                        "name": "study-macbook.home",
                        "lastSeen": now - 15,
                        "nameUpdated": now - 3600,
                    }
                ],
            },
            {
                "id": 4,
                "hwaddr": "aa:bb:cc:10:04:04",
                "interface": "eth0",
                "firstSeen": now - 604800,
                "lastQuery": now - 120,
                "numQueries": 9640,
                "macVendor": "Sony Interactive Entertainment",
                "ips": [
                    {
                        "ip": "192.168.10.35",
                        "name": "livingroom-console.home",
                        "lastSeen": now - 120,
                        "nameUpdated": now - 7200,
                    }
                ],
            },
            {
                "id": 5,
                "hwaddr": "aa:bb:cc:10:05:05",
                "interface": "eth0",
                "firstSeen": now - 604800,
                "lastQuery": now - 310,
                "numQueries": 11200,
                "macVendor": "LG Electronics",
                "ips": [
                    {
                        "ip": "192.168.10.40",
                        "name": "family-oled-tv.home",
                        "lastSeen": now - 310,
                        "nameUpdated": now - 7200,
                    }
                ],
            },
            {
                "id": 6,
                "hwaddr": "aa:bb:cc:10:06:06",
                "interface": "eth0",
                "firstSeen": now - 604800,
                "lastQuery": now - 1800,
                "numQueries": 3120,
                "macVendor": "Espressif Inc.",
                "ips": [
                    {
                        "ip": "192.168.10.55",
                        "name": "thermostat-hub.home",
                        "lastSeen": now - 1800,
                        "nameUpdated": now - 86400,
                    }
                ],
            },
        ]

        self._clients: list[dict[str, Any]] = [
            {
                "id": 1,
                "client": "aa:bb:cc:10:01:01",
                "name": "kids-ipad.home",
                "comment": "Kids iPad",
                "groups": [0, 1, 2],
                "date_added": now - 172800,
                "date_modified": now - 86400,
            },
            {
                "id": 2,
                "client": "aa:bb:cc:10:02:02",
                "name": "teen-galaxy.home",
                "comment": "Teen Phone",
                "groups": [0, 1],
                "date_added": now - 172800,
                "date_modified": now - 86400,
            },
        ]

        self._domains: list[dict[str, Any]] = [
            {
                "id": 1,
                "domain": "(^|\\.)(tiktok\\.com|tiktokv\\.com|tiktokcdn\\.com|tiktokcdn-us\\.com|byteoversea\\.com|ibytedtos\\.com|musical\\.ly)$",
                "type": "deny",
                "kind": "regex",
                "groups": [2],
                "comment": "NCC Managed: TikTok",
                "enabled": True,
                "date_added": now - 86400,
                "date_modified": now - 86400,
            },
            {
                "id": 2,
                "domain": "(^|\\.)poki\\.com$",
                "type": "deny",
                "kind": "regex",
                "groups": [0],
                "comment": "Custom deny (poki.com) [Entire Network]",
                "enabled": True,
                "date_added": now - 43200,
                "date_modified": now - 43200,
            },
        ]

    @property
    def base_url(self) -> str:
        return "demo://pi.hole.sandbox"

    @property
    def has_password(self) -> bool:
        return True

    def authenticate(self, force: bool = False) -> str:
        _ = force
        return "demo-sid"

    def logout(self) -> None:
        return None

    def check_connection(self) -> dict[str, Any]:
        with self._lock:
            return {
                "connected": True,
                "demo_mode": True,
                "base_url": self.base_url,
                "latency_ms": 1.2,
                "version": {
                    "core": {"local": {"version": "v6.0-demo"}},
                    "ftl": {"local": {"version": "v6.0-demo"}},
                    "web": {"local": {"version": "v6.0-demo"}},
                },
                "blocking": "enabled" if self._blocking_enabled else "disabled",
                "timer": self._blocking_timer,
            }

    def get_version(self) -> dict[str, Any]:
        return {"version": {"core": "v6.0-demo", "ftl": "v6.0-demo"}}

    def get_blocking_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "blocking": "enabled" if self._blocking_enabled else "disabled",
                "timer": self._blocking_timer,
            }

    def set_blocking_status(
        self, enabled: bool, timer_seconds: int | None = None
    ) -> dict[str, Any]:
        with self._lock:
            self._blocking_enabled = bool(enabled)
            self._blocking_timer = timer_seconds if not enabled else None
            return self.get_blocking_status()

    def _generate_queries(self) -> list[dict[str, Any]]:
        now = time.time()
        samples = [
            ("192.168.10.21", "kids-ipad.home", "www.youtube.com", "A", "FORWARDED"),
            ("192.168.10.21", "kids-ipad.home", "rr2---sn-4g5ednsz.googlevideo.com", "HTTPS", "FORWARDED"),
            ("192.168.10.21", "kids-ipad.home", "tr.rbxcdn.com", "A", "FORWARDED"),
            ("192.168.10.21", "kids-ipad.home", "www.roblox.com", "A", "CACHE"),
            ("192.168.10.21", "kids-ipad.home", "log-va.tiktokv.com", "A", "REGEX"),
            ("192.168.10.21", "kids-ipad.home", "www.khanacademy.org", "A", "FORWARDED"),
            ("192.168.10.21", "kids-ipad.home", "games.poki.com", "A", "REGEX"),
            ("192.168.10.22", "teen-galaxy.home", "www.instagram.com", "HTTPS", "FORWARDED"),
            ("192.168.10.22", "teen-galaxy.home", "gateway.discord.gg", "A", "FORWARDED"),
            ("192.168.10.22", "teen-galaxy.home", "open.spotify.com", "A", "CACHE"),
            ("192.168.10.22", "teen-galaxy.home", "doubleclick.net", "A", "GRAVITY"),
            ("192.168.10.10", "study-macbook.home", "api.github.com", "A", "FORWARDED"),
            ("192.168.10.10", "study-macbook.home", "docs.google.com", "HTTPS", "CACHE"),
            ("192.168.10.10", "study-macbook.home", "chatgpt.com", "A", "FORWARDED"),
            ("192.168.10.10", "study-macbook.home", "googleads.g.doubleclick.net", "A", "GRAVITY"),
            ("192.168.10.35", "livingroom-console.home", "fortnite.com", "A", "FORWARDED"),
            ("192.168.10.35", "livingroom-console.home", "playstation.net", "A", "CACHE"),
            ("192.168.10.40", "family-oled-tv.home", "www.netflix.com", "A", "FORWARDED"),
            ("192.168.10.40", "family-oled-tv.home", "ipv4-c001.nflxvideo.net", "A", "CACHE"),
            ("192.168.10.40", "family-oled-tv.home", "disneyplus.com", "A", "FORWARDED"),
            ("192.168.10.55", "thermostat-hub.home", "time.cloudflare.com", "A", "CACHE"),
        ]
        queries: list[dict[str, Any]] = []
        qid = 9000
        # Spread queries across the last 22 hours for realistic hourly charts
        for hour_offset in range(22):
            for idx, (ip, host, dom, qtype, base_status) in enumerate(samples):
                ts = now - (hour_offset * 3600) - (idx * 75)
                qid -= 1
                queries.append(
                    {
                        "id": qid,
                        "time": ts,
                        "type": qtype,
                        "domain": dom,
                        "status": base_status,
                        "client": {"ip": ip, "name": host},
                        "reply": {"type": "IP", "time": 0.008},
                    }
                )
        return queries

    def get_summary(self) -> dict[str, Any]:
        qs = self._generate_queries()
        blocked = sum(1 for q in qs if q["status"] in ("GRAVITY", "REGEX", "DENYLIST"))
        total = len(qs)
        return {
            "queries": {
                "total": total,
                "blocked": blocked,
                "percent_blocked": round((blocked / total) * 100.0, 1) if total else 0.0,
                "unique_domains": len({q["domain"] for q in qs}),
                "frequency": round(total / 86400.0, 2),
            }
        }

    def get_history(self) -> dict[str, Any]:
        now = int(time.time() // 600) * 600
        history = []
        for step in range(36):
            ts = now - ((35 - step) * 1200)
            hour = time.localtime(ts).tm_hour
            weight = 1 if hour < 7 else (4 if 16 <= hour <= 22 else 2)
            total = 28 * weight + ((step * 7) % 19)
            blocked = max(3, int(total * 0.23))
            history.append(
                {
                    "timestamp": ts,
                    "total": total,
                    "blocked": blocked,
                    "cached": int((total - blocked) * 0.45),
                    "forwarded": total - blocked - int((total - blocked) * 0.45),
                }
            )
        return {"history": history}

    def get_network_devices(
        self, max_devices: int = 500, max_addresses: int = 10
    ) -> list[dict[str, Any]]:
        _ = (max_devices, max_addresses)
        with self._lock:
            return [dict(d) for d in self._devices]

    def get_clients(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(c, groups=list(c["groups"])) for c in self._clients]

    def create_client(
        self,
        client_identifier: str,
        groups: list[int],
        comment: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            existing = next(
                (
                    c
                    for c in self._clients
                    if str(c["client"]).lower() == client_identifier.lower()
                ),
                None,
            )
            if existing is not None:
                existing["groups"] = sorted(set(groups))
                existing["comment"] = comment
                existing["date_modified"] = int(time.time())
                return {"clients": [dict(existing)]}
            entry = {
                "id": self._next_client_id,
                "client": client_identifier,
                "name": "",
                "comment": comment,
                "groups": sorted(set(groups)),
                "date_added": int(time.time()),
                "date_modified": int(time.time()),
            }
            self._next_client_id += 1
            self._clients.append(entry)
            return {"clients": [dict(entry)]}

    def update_client(
        self,
        client_identifier: str,
        groups: list[int],
        comment: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            for c in self._clients:
                if str(c["client"]).lower() == client_identifier.lower():
                    c["groups"] = sorted(set(groups))
                    c["comment"] = comment
                    c["date_modified"] = int(time.time())
                    return {"clients": [dict(c)]}
            return self.create_client(client_identifier, groups, comment)

    def delete_client(self, client_identifier: str) -> None:
        with self._lock:
            self._clients = [
                c
                for c in self._clients
                if str(c["client"]).lower() != client_identifier.lower()
            ]

    def get_groups(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(g) for g in self._groups]

    def create_group(
        self, name: str, comment: str = "", enabled: bool = True
    ) -> dict[str, Any]:
        with self._lock:
            for g in self._groups:
                if g["name"] == name:
                    return {"groups": [dict(g)]}
            entry = {
                "id": self._next_group_id,
                "name": name,
                "comment": comment,
                "enabled": enabled,
                "date_added": int(time.time()),
                "date_modified": int(time.time()),
            }
            self._next_group_id += 1
            self._groups.append(entry)
            return {"groups": [dict(entry)]}

    def get_domains(
        self,
        domain_type: str | None = None,
        kind: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(d, groups=list(d["groups"])) for d in self._domains]
            if domain_type:
                items = [d for d in items if d["type"] == domain_type]
            if kind:
                items = [d for d in items if d["kind"] == kind]
            return items

    def add_domains(
        self,
        domain_type: str,
        kind: str,
        domains: str | list[str],
        groups: list[int],
        comment: str = "",
        enabled: bool = True,
    ) -> dict[str, Any]:
        dom_list = [domains] if isinstance(domains, str) else list(domains)
        now = int(time.time())
        with self._lock:
            for dom_str in dom_list:
                existing = next(
                    (
                        d
                        for d in self._domains
                        if d["domain"] == dom_str
                        and d["type"] == domain_type
                        and d["kind"] == kind
                    ),
                    None,
                )
                if existing is not None:
                    existing["groups"] = sorted(set(groups))
                    existing["comment"] = comment
                    existing["enabled"] = enabled
                    existing["date_modified"] = now
                else:
                    self._domains.append(
                        {
                            "id": self._next_domain_id,
                            "domain": dom_str,
                            "type": domain_type,
                            "kind": kind,
                            "groups": sorted(set(groups)),
                            "comment": comment,
                            "enabled": enabled,
                            "date_added": now,
                            "date_modified": now,
                        }
                    )
                    self._next_domain_id += 1
            return {"domains": self.get_domains(domain_type, kind)}

    def update_domain(
        self,
        domain_type: str,
        kind: str,
        domain: str,
        groups: list[int],
        comment: str = "",
        enabled: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            for d in self._domains:
                if (
                    d["domain"] == domain
                    and d["type"] == domain_type
                    and d["kind"] == kind
                ):
                    d["groups"] = sorted(set(groups))
                    d["comment"] = comment
                    d["enabled"] = enabled
                    d["date_modified"] = int(time.time())
                    return {"domains": [dict(d)]}
            return self.add_domains(
                domain_type, kind, domain, groups=groups, comment=comment, enabled=enabled
            )

    def delete_domain(self, domain_type: str, kind: str, domain: str) -> None:
        with self._lock:
            self._domains = [
                d
                for d in self._domains
                if not (
                    d["domain"] == domain
                    and d["type"] == domain_type
                    and d["kind"] == kind
                )
            ]

    def get_queries(
        self,
        *,
        length: int = 1000,
        from_ts: float | None = None,
        until_ts: float | None = None,
        client_ip: str | None = None,
        domain: str | None = None,
        upstream: str | None = None,
    ) -> list[dict[str, Any]]:
        _ = upstream
        qs = self._generate_queries()
        if from_ts is not None:
            qs = [q for q in qs if q["time"] >= from_ts]
        if until_ts is not None:
            qs = [q for q in qs if q["time"] <= until_ts]
        if client_ip:
            qs = [q for q in qs if q["client"]["ip"] == client_ip]
        if domain:
            pattern = re.escape(domain).replace("\\*", ".*")
            rx = re.compile(pattern, re.IGNORECASE)
            qs = [q for q in qs if rx.search(q["domain"])]
        return qs[:length]

    def fetch_parallel_snapshot(self, query_limit: int = 1500) -> dict[str, Any]:
        return {
            "summary": self.get_summary(),
            "blocking": self.get_blocking_status(),
            "history": self.get_history(),
            "devices": self.get_network_devices(),
            "clients": self.get_clients(),
            "groups": self.get_groups(),
            "domains": self.get_domains(),
            "queries": self.get_queries(length=query_limit),
        }
