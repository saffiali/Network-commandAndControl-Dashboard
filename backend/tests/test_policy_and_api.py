"""Integration tests for FastAPI Admin PIN security, kill-switch, bulk policies, conflicts, and Demo Sandbox."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
from urllib.parse import unquote

from fastapi.testclient import TestClient
import httpx
import respx

from app.core.config import Settings
from app.main import create_app


class FakePiHoleState:
    """In-memory stateful Pi-hole v6 API simulator."""

    def __init__(self) -> None:
        self.groups: list[dict[str, Any]] = [
            {
                "id": 0,
                "name": "Default",
                "comment": "The default group",
                "enabled": True,
            }
        ]
        self.clients: list[dict[str, Any]] = []
        self.domains: list[dict[str, Any]] = [
            {
                "id": 99,
                "domain": "www.youtube.com",
                "type": "allow",
                "kind": "exact",
                "groups": [0],
                "comment": "Pre-existing global allow",
                "enabled": True,
                "date_added": int(time.time()) - 3600,
            }
        ]
        self.devices: list[dict[str, Any]] = [
            {
                "id": 1,
                "hwaddr": "11:22:33:44:55:66",
                "interface": "eth0",
                "firstSeen": int(time.time()) - 7200,
                "lastQuery": int(time.time()) - 30,
                "numQueries": 310,
                "macVendor": "Samsung Electronics",
                "ips": [
                    {
                        "ip": "192.168.10.88",
                        "name": "kids-tablet.home",
                        "lastSeen": int(time.time()) - 30,
                    }
                ],
            },
            {
                "id": 2,
                "hwaddr": "aa:bb:cc:dd:ee:02",
                "interface": "eth0",
                "firstSeen": int(time.time()) - 7200,
                "lastQuery": int(time.time()) - 20,
                "numQueries": 180,
                "macVendor": "Sony Interactive",
                "ips": [
                    {
                        "ip": "192.168.10.89",
                        "name": "kids-console.home",
                        "lastSeen": int(time.time()) - 20,
                    }
                ],
            },
        ]
        self._next_gid = 1
        self._next_did = 100

    def mount(self, router: respx.MockRouter) -> None:
        router.post("http://pi.hole/api/auth").mock(
            return_value=httpx.Response(
                200,
                json={
                    "session": {
                        "valid": True,
                        "sid": "mock-sid",
                        "csrf": "mock-csrf",
                        "validity": 1800,
                    }
                },
            )
        )
        router.delete("http://pi.hole/api/auth").mock(
            return_value=httpx.Response(204)
        )
        router.get("http://pi.hole/api/info/version").mock(
            return_value=httpx.Response(200, json={"version": {"ftl": "v6.0"}})
        )
        router.get("http://pi.hole/api/dns/blocking").mock(
            return_value=httpx.Response(
                200, json={"blocking": "enabled", "timer": None}
            )
        )
        router.post("http://pi.hole/api/dns/blocking").mock(
            return_value=httpx.Response(
                200, json={"blocking": "disabled", "timer": 300}
            )
        )
        router.get("http://pi.hole/api/stats/summary").mock(
            return_value=httpx.Response(
                200,
                json={
                    "queries": {
                        "total": 1000,
                        "blocked": 250,
                        "percent_blocked": 25.0,
                        "unique_domains": 120,
                        "frequency": 0.4,
                    }
                },
            )
        )
        router.get("http://pi.hole/api/history").mock(
            return_value=httpx.Response(200, json={"history": []})
        )
        router.get("http://pi.hole/api/network/devices").mock(
            side_effect=lambda _req: httpx.Response(200, json={"devices": self.devices})
        )
        router.get("http://pi.hole/api/queries").mock(
            return_value=httpx.Response(
                200,
                json={
                    "queries": [
                        {
                            "id": 1,
                            "time": time.time() - 10,
                            "type": "A",
                            "domain": "www.roblox.com",
                            "status": "FORWARDED",
                            "client": {
                                "ip": "192.168.10.88",
                                "name": "kids-tablet.home",
                            },
                            "reply": {"type": "IP", "time": 0.01},
                        }
                    ]
                },
            )
        )

        router.get("http://pi.hole/api/groups").mock(
            side_effect=lambda _req: httpx.Response(200, json={"groups": self.groups})
        )

        def create_group(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode())
            g = {
                "id": self._next_gid,
                "name": body["name"],
                "comment": body.get("comment"),
                "enabled": body.get("enabled", True),
            }
            self._next_gid += 1
            self.groups.append(g)
            return httpx.Response(201, json={"groups": [g]})

        router.post("http://pi.hole/api/groups").mock(side_effect=create_group)

        router.get("http://pi.hole/api/clients").mock(
            side_effect=lambda _req: httpx.Response(200, json={"clients": self.clients})
        )

        def create_client(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode())
            c = {
                "id": len(self.clients) + 1,
                "client": body["client"],
                "groups": body["groups"],
                "comment": body.get("comment", ""),
            }
            self.clients.append(c)
            return httpx.Response(201, json={"clients": [c]})

        def update_client(req: httpx.Request) -> httpx.Response:
            cid = unquote(req.url.path.split("/api/clients/", 1)[1])
            body = json.loads(req.content.decode())
            for c in self.clients:
                if c["client"].lower() == cid.lower():
                    c["groups"] = body["groups"]
                    c["comment"] = body.get("comment", "")
                    return httpx.Response(200, json={"clients": [c]})
            return httpx.Response(404)

        def delete_client(req: httpx.Request) -> httpx.Response:
            cid = unquote(req.url.path.split("/api/clients/", 1)[1])
            self.clients = [
                c for c in self.clients if c["client"].lower() != cid.lower()
            ]
            return httpx.Response(204)

        router.post("http://pi.hole/api/clients").mock(side_effect=create_client)
        router.put(url__regex=r"http://pi\.hole/api/clients/.+").mock(
            side_effect=update_client
        )
        router.delete(url__regex=r"http://pi\.hole/api/clients/.+").mock(
            side_effect=delete_client
        )

        def list_domains(req: httpx.Request) -> httpx.Response:
            path = req.url.path
            items = list(self.domains)
            if path.startswith("/api/domains/"):
                parts = [p for p in path.split("/api/domains/", 1)[1].split("/") if p]
                if len(parts) >= 1 and parts[0] in ("allow", "deny"):
                    items = [d for d in items if d["type"] == parts[0]]
                if len(parts) >= 2 and parts[1] in ("exact", "regex"):
                    items = [d for d in items if d["kind"] == parts[1]]
            return httpx.Response(200, json={"domains": items})

        def add_domains(req: httpx.Request) -> httpx.Response:
            parts = req.url.path.split("/api/domains/", 1)[1].split("/")
            d_type, d_kind = parts[0], parts[1]
            body = json.loads(req.content.decode())
            doms = (
                body["domain"]
                if isinstance(body["domain"], list)
                else [body["domain"]]
            )
            for d_str in doms:
                self.domains.append(
                    {
                        "id": self._next_did,
                        "domain": d_str,
                        "type": d_type,
                        "kind": d_kind,
                        "groups": body.get("groups", [0]),
                        "comment": body.get("comment", ""),
                        "enabled": body.get("enabled", True),
                        "date_added": int(time.time()),
                    }
                )
                self._next_did += 1
            return httpx.Response(201, json={"domains": self.domains})

        def update_domain(req: httpx.Request) -> httpx.Response:
            tail = req.url.path.split("/api/domains/", 1)[1]
            d_type, d_kind, enc_dom = tail.split("/", 2)
            dom_str = unquote(enc_dom)
            body = json.loads(req.content.decode())
            for d in self.domains:
                if (
                    d["domain"] == dom_str
                    and d["type"] == d_type
                    and d["kind"] == d_kind
                ):
                    d["groups"] = body["groups"]
                    d["enabled"] = body.get("enabled", True)
                    return httpx.Response(200, json={"domains": [d]})
            return httpx.Response(404)

        def delete_domain(req: httpx.Request) -> httpx.Response:
            tail = req.url.path.split("/api/domains/", 1)[1]
            d_type, d_kind, enc_dom = tail.split("/", 2)
            dom_str = unquote(enc_dom)
            self.domains = [
                d
                for d in self.domains
                if not (
                    d["domain"] == dom_str
                    and d["type"] == d_type
                    and d["kind"] == d_kind
                )
            ]
            return httpx.Response(204)

        router.get(url__regex=r"http://pi\.hole/api/domains.*").mock(
            side_effect=list_domains
        )
        router.post(
            url__regex=r"http://pi\.hole/api/domains/(allow|deny)/(exact|regex)$"
        ).mock(side_effect=add_domains)
        router.put(
            url__regex=r"http://pi\.hole/api/domains/(allow|deny)/(exact|regex)/.*"
        ).mock(side_effect=update_domain)
        router.delete(
            url__regex=r"http://pi\.hole/api/domains/(allow|deny)/(exact|regex)/.*"
        ).mock(side_effect=delete_domain)


def test_end_to_end_onboarding_killswitch_batch_services_conflicts_and_custom_rules(
    tmp_path: Path,
) -> None:
    fake_pihole = FakePiHoleState()
    settings = Settings(
        PIHOLE_BASE_URL="http://pi.hole",
        PIHOLE_PASSWORD="",
        DASHBOARD_ADMIN_PASSWORD="",
        SQLITE_PATH=tmp_path / "test_ncc.db",
        PAUSE_WORKER_INTERVAL_SECONDS=60,
    )

    with respx.mock(assert_all_called=False) as router:
        fake_pihole.mount(router)
        app = create_app(settings)

        with TestClient(app) as client:
            assert client.get("/api/v1/overview").status_code == 403
            assert client.get("/api/v1/auth/status").json()["setup_required"] is True

            # Complete initial setup
            setup_res = client.post(
                "/api/v1/auth/setup",
                json={
                    "admin_password": "parent-pin-2026",
                    "pihole_base_url": "http://pi.hole",
                    "pihole_password": "test-pihole-secret",
                },
            )
            assert setup_res.status_code == 200
            assert setup_res.json()["authenticated"] is True

            # Expired Bearer header must gracefully fall back to valid session cookie
            ov = client.get(
                "/api/v1/overview",
                headers={"Authorization": "Bearer expired.invalid"},
            )
            assert ov.status_code == 200
            assert ov.json()["kpis"]["total_devices"] == 2

            # Tag both devices as Kids and test Bulk Profile Internet Pause & Resume All
            for dkey, dname in [
                ("11:22:33:44:55:66", "Kids Tablet"),
                ("aa:bb:cc:dd:ee:02", "Kids Console"),
            ]:
                client.put(
                    f"/api/v1/devices/{dkey}/profile",
                    json={"display_name": dname, "profile_tag": "Kids"},
                )

            bulk_pause = client.post(
                "/api/v1/policies/bulk-internet",
                json={
                    "scope": "profile",
                    "profile_tag": "Kids",
                    "blocked": True,
                    "duration_minutes": 30,
                    "reason": "Dinner time",
                },
            )
            assert bulk_pause.status_code == 200
            assert bulk_pause.json()["count"] == 2

            # Exclusive kill-switch: Group 0 excluded during pause across MAC + IP targets
            for c_entry in fake_pihole.clients:
                assert 0 not in c_entry["groups"]
            ks_rule = next(d for d in fake_pihole.domains if d["domain"] == ".*")
            assert 0 not in ks_rule["groups"]

            bulk_resume = client.post(
                "/api/v1/policies/bulk-internet",
                json={"scope": "all_paused", "blocked": False},
            )
            assert bulk_resume.status_code == 200
            assert bulk_resume.json()["count"] == 2

            # Batch service preset (Kids Pack) + Default Group whitelist conflict detection
            batch_res = client.post(
                "/api/v1/policies/services/batch",
                json={
                    "service_ids": ["youtube", "roblox", "tiktok"],
                    "blocked": True,
                    "scope": "device",
                    "device_keys": ["11:22:33:44:55:66"],
                },
            )
            assert batch_res.status_code == 200

            matrix = client.get("/api/v1/policies/matrix").json()
            conflicts = matrix["whitelist_conflicts"]
            assert any(
                c["domain"] == "www.youtube.com" and c["service_id"] == "youtube"
                for c in conflicts
            )

            # Custom website rule: paste full URL, toggle enabled, and opposite-action conflict cleanup
            allow_res = client.post(
                "/api/v1/policies/domains",
                json={
                    "domain": "https://www.miniclip.com/games?cat=all",
                    "action": "allow",
                    "include_subdomains": True,
                    "scope": "device",
                    "device_keys": ["11:22:33:44:55:66"],
                },
            )
            assert allow_res.status_code == 200
            compiled = allow_res.json()["rule"]["domain"]
            assert compiled == "(^|\\.)miniclip\\.com$"

            # Now blocking the same domain on the same device must remove the conflicting allow rule!
            deny_res = client.post(
                "/api/v1/policies/domains",
                json={
                    "domain": "miniclip.com",
                    "action": "deny",
                    "include_subdomains": True,
                    "scope": "device",
                    "device_keys": ["11:22:33:44:55:66"],
                },
            )
            assert deny_res.status_code == 200
            assert not any(
                d["domain"] == compiled and d["type"] == "allow"
                for d in fake_pihole.domains
            )
            assert any(
                d["domain"] == compiled and d["type"] == "deny"
                for d in fake_pihole.domains
            )

            # Pause and re-enable the custom domain rule without deleting
            tog = client.patch(
                "/api/v1/policies/domains/toggle",
                json={
                    "action": "deny",
                    "kind": "regex",
                    "domain": compiled,
                    "enabled": False,
                },
            )
            assert tog.status_code == 200
            assert tog.json()["enabled"] is False

            # Explore queries by device_key with summary stats
            q_res = client.get(
                "/api/v1/queries", params={"device_key": "11:22:33:44:55:66"}
            )
            assert q_res.status_code == 200
            assert q_res.json()["count"] == 1
            assert q_res.json()["stats"]["allowed"] == 1


def test_interactive_demo_sandbox_mode_end_to_end(tmp_path: Path) -> None:
    settings = Settings(
        PIHOLE_BASE_URL="http://pi.hole",
        SQLITE_PATH=tmp_path / "demo_ncc.db",
        PAUSE_WORKER_INTERVAL_SECONDS=60,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        setup_res = client.post(
            "/api/v1/auth/setup",
            json={
                "admin_password": "demo-pin",
                "demo_mode": True,
            },
        )
        assert setup_res.status_code == 200
        assert setup_res.json()["demo_mode"] is True

        ov = client.get("/api/v1/overview").json()
        assert ov["pihole"]["demo_mode"] is True
        assert ov["kpis"]["total_devices"] == 6

        devs = client.get("/api/v1/devices").json()["devices"]
        kids_ipad = next(d for d in devs if d["display_name"] == "Kids iPad")
        ins = client.get(
            f"/api/v1/devices/{kids_ipad['device_key']}/insights"
        ).json()
        assert ins["summary"]["total_queries"] > 0

        pause = client.post(
            f"/api/v1/policies/devices/{kids_ipad['device_key']}/internet",
            json={"blocked": True, "duration_minutes": 15},
        )
        assert pause.status_code == 200
        assert pause.json()["internet_blocked"] is True
