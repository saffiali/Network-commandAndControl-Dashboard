"""Unit tests for domain classification, device correlation, extender splitting, and usage insights."""

from __future__ import annotations

import time

from app.services.policy_engine import normalize_custom_domain_input
from app.services.service_catalog import classify_domain, extract_root_domain
from app.services.usage_analytics import build_device_insights, correlate_devices


def test_cdn_and_service_classification() -> None:
    yt = classify_domain("rr4---sn-ab5l6nzy.googlevideo.com")
    assert yt["service_id"] == "youtube"
    assert yt["service_name"] == "YouTube"
    assert yt["category"] == "Video & Streaming"

    tt = classify_domain("log-va.tiktokv.com")
    assert tt["service_id"] == "tiktok"
    assert tt["service_name"] == "TikTok"
    assert tt["category"] == "Social Media"

    rbx = classify_domain("tr.rbxcdn.com")
    assert rbx["service_id"] == "roblox"
    assert rbx["category"] == "Gaming"

    doh = classify_domain("use-application-dns.net")
    assert doh["service_id"] == "doh_bypass"
    assert doh["category"] == "Safety & Security"


def test_extract_root_domain_and_url_normalization() -> None:
    assert extract_root_domain("news.files.bbci.co.uk") == "bbci.co.uk"
    assert extract_root_domain("www.miniclip.com.") == "miniclip.com"

    kind, compiled, label = normalize_custom_domain_input(
        "HTTPS://WWW.Poki.com/en/games?ref=home#top", include_subdomains=True
    )
    assert kind == "regex"
    assert compiled == "(^|\\.)poki\\.com$"
    assert label == "poki.com"

    kind_exact, compiled_exact, label_exact = normalize_custom_domain_input(
        "portal.school.edu", include_subdomains=False
    )
    assert kind_exact == "exact"
    assert compiled_exact == "portal.school.edu"
    assert label_exact == "portal.school.edu"


def test_correlate_devices_and_effective_blocked_services() -> None:
    now = int(time.time())
    network_devices = [
        {
            "id": 1,
            "hwaddr": "AA:BB:CC:DD:EE:FF",
            "interface": "eth0",
            "firstSeen": now - 86400,
            "lastQuery": now - 60,
            "numQueries": 520,
            "macVendor": "Apple, Inc.",
            "ips": [
                {"ip": "192.168.10.45", "name": "kids-ipad.home", "lastSeen": now - 60}
            ],
        }
    ]
    configured_clients = [
        {
            "id": 3,
            "client": "aa:bb:cc:dd:ee:ff",
            "comment": "Kids Tablet",
            "groups": [0, 2, 5],
        }
    ]
    groups = [
        {"id": 0, "name": "Default", "enabled": True},
        {"id": 2, "name": "ncc_internet_blocked", "enabled": True},
        {"id": 5, "name": "ncc_svc_tiktok", "enabled": True},
    ]
    queries = [
        {
            "id": 101,
            "time": now - 120,
            "type": "A",
            "domain": "m.youtube.com",
            "status": "FORWARDED",
            "client": {"ip": "192.168.10.45", "name": "kids-ipad.home"},
            "reply": {"type": "IP", "time": 0.012},
        },
        {
            "id": 102,
            "time": now - 90,
            "type": "HTTPS",
            "domain": "api16-normal-c.tiktokv.com",
            "status": "REGEX",
            "client": {"ip": "192.168.10.45", "name": "kids-ipad.home"},
            "reply": {"type": "IP", "time": 0.001},
        },
    ]
    local_profiles = {
        "aa:bb:cc:dd:ee:ff": {
            "display_name": "Kids iPad",
            "profile_tag": "Kids",
            "device_type": "tablet",
            "owner_name": "Child",
            "notes": "School + games",
        }
    }
    timed_pauses = {
        "aa:bb:cc:dd:ee:ff": {
            "device_key": "aa:bb:cc:dd:ee:ff",
            "client_identifier": "aa:bb:cc:dd:ee:ff",
            "paused_until": now + 1800,
            "reason": "Homework",
        }
    }

    roster = correlate_devices(
        network_devices=network_devices,
        configured_clients=configured_clients,
        groups=groups,
        queries=queries,
        local_profiles=local_profiles,
        timed_pauses=timed_pauses,
        global_blocked_services=["adult_nsfw"],
    )
    assert len(roster) == 1
    dev = roster[0]
    assert dev["display_name"] == "Kids iPad"
    assert dev["profile_tag"] == "Kids"
    assert dev["internet_blocked"] is True
    assert dev["access_state"] == "paused"
    assert dev["blocked_services"] == ["tiktok"]
    assert dev["effective_blocked_services"] == ["adult_nsfw", "tiktok"]

    insights = build_device_insights(
        device=dev,
        device_queries=queries,
        global_blocked_services=["adult_nsfw"],
    )
    assert insights["summary"]["total_queries"] == 2
    assert insights["summary"]["allowed_queries"] == 1
    assert insights["summary"]["blocked_queries"] == 1
    assert len(insights["hourly_timeline"]) == 24
    assert insights["top_visited_domains"][0]["root_domain"] == "youtube.com"
    assert insights["top_blocked_domains"][0]["root_domain"] == "tiktokv.com"


def test_wifi_extender_proxy_mac_splitting_and_private_dns_detection() -> None:
    now = int(time.time())
    network_devices = [
        {
            "id": 11,
            "hwaddr": "aa:bb:cc:11:22:33",
            "interface": "eth0",
            "firstSeen": now - 86400,
            "lastQuery": now - 10,
            "numQueries": 500,
            "macVendor": "",
            "ips": [
                {"ip": "192.168.10.88", "name": "android-phone.home", "lastSeen": now - 10}
            ],
        },
        {
            "id": 15,
            "hwaddr": "aa:bb:cc:99:99:99",  # Shared Wi-Fi extender proxy MAC
            "interface": "eth0",
            "firstSeen": now - 86400,
            "lastQuery": now - 5,
            "numQueries": 2000,
            "macVendor": "",
            "ips": [
                {"ip": "192.168.10.81", "name": "wifi-extender.home", "lastSeen": now - 5},
                {"ip": "192.168.10.155", "name": "nursery-cam.home", "lastSeen": now - 5},
                {"ip": "192.168.10.227", "name": "android-phone.home", "lastSeen": now - 60},
            ],
        },
    ]
    queries = [
        {
            "id": 1,
            "time": now - 20,
            "type": "SVCB",
            "domain": "_dns.resolver.arpa",
            "status": "SPECIAL_DOMAIN",
            "client": {"ip": "192.168.10.88", "name": "android-phone.home"},
        },
        {
            "id": 2,
            "time": now - 15,
            "type": "SVCB",
            "domain": "_dns.resolver.arpa",
            "status": "SPECIAL_DOMAIN",
            "client": {"ip": "192.168.10.88", "name": "android-phone.home"},
        },
    ]
    roster = correlate_devices(
        network_devices=network_devices,
        configured_clients=[],
        groups=[{"id": 0, "name": "Default", "enabled": True}],
        queries=queries,
        local_profiles={},
        timed_pauses={},
    )
    by_name = {d["display_name"]: d for d in roster}
    assert "wifi-extender.home" in by_name
    assert "nursery-cam.home" in by_name
    assert "android-phone.home" in by_name

    assert by_name["nursery-cam.home"]["mac_address"] is None
    assert by_name["nursery-cam.home"]["device_key"] == "192.168.10.155"

    phone = by_name["android-phone.home"]
    assert "192.168.10.88" in phone["active_ips"]
    assert "192.168.10.227" in phone["active_ips"]
    assert phone["dns_bypass_suspected"] is True
