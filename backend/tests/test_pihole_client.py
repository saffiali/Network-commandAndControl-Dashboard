"""Unit tests for PiHoleV6Client session management, 401 auto-renewal, processed.errors, and retries."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.pihole.client import PiHoleV6Client
from app.pihole.exceptions import PiHoleError


@respx.mock
def test_pihole_client_authenticates_and_renews_sid_on_401() -> None:
    auth_calls = 0

    def auth_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal auth_calls
        auth_calls += 1
        return httpx.Response(
            200,
            json={
                "session": {
                    "valid": True,
                    "totp": False,
                    "sid": f"sid-token-{auth_calls}",
                    "csrf": "csrf-1",
                    "validity": 1800,
                }
            },
        )

    respx.post("http://pi.hole/api/auth").mock(side_effect=auth_handler)
    delete_route = respx.delete("http://pi.hole/api/auth").mock(
        return_value=httpx.Response(204)
    )

    summary_calls = 0

    def summary_handler(request: httpx.Request) -> httpx.Response:
        nonlocal summary_calls
        summary_calls += 1
        if summary_calls == 1:
            return httpx.Response(
                401,
                json={"error": {"key": "unauthorized", "message": "Expired"}},
            )
        assert request.headers.get("X-FTL-SID") == "sid-token-2"
        return httpx.Response(
            200,
            json={"queries": {"total": 4200, "blocked": 950, "percent_blocked": 22.6}},
        )

    respx.get("http://pi.hole/api/stats/summary").mock(side_effect=summary_handler)

    client = PiHoleV6Client(
        base_url="http://pi.hole/",
        password="test-pihole-password",
    )
    summary = client.get_summary()
    assert summary["queries"]["total"] == 4200
    assert auth_calls == 2
    assert summary_calls == 2

    client.logout()
    assert delete_route.called


@respx.mock
def test_pihole_client_retries_transient_503_with_tenacity() -> None:
    respx.post("http://pi.hole/api/auth").mock(
        return_value=httpx.Response(
            200,
            json={
                "session": {
                    "valid": True,
                    "sid": "sid-ok",
                    "csrf": "csrf-ok",
                    "validity": 1800,
                }
            },
        )
    )

    attempts = 0

    def flaky_blocking(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            return httpx.Response(503, json={"error": {"message": "Busy"}})
        return httpx.Response(200, json={"blocking": "enabled", "timer": None})

    respx.get("http://pi.hole/api/dns/blocking").mock(side_effect=flaky_blocking)

    client = PiHoleV6Client(
        base_url="http://pi.hole",
        password="test-pihole-password",
    )
    status = client.get_blocking_status()
    assert status["blocking"] == "enabled"
    assert attempts == 2


@respx.mock
def test_pihole_client_surfaces_processed_errors_while_ignoring_duplicates() -> None:
    respx.post("http://pi.hole/api/auth").mock(
        return_value=httpx.Response(
            200,
            json={"session": {"valid": True, "sid": "sid-1", "validity": 1800}},
        )
    )
    respx.post("http://pi.hole/api/groups").mock(
        return_value=httpx.Response(
            201,
            json={
                "groups": [],
                "processed": {
                    "errors": [
                        {"item": "ncc_svc_tiktok", "error": "The item is already present"}
                    ]
                },
            },
        )
    )
    client = PiHoleV6Client(base_url="http://pi.hole", password="pw")
    # Duplicate warning should be tolerated idempotently
    client.create_group("ncc_svc_tiktok")

    respx.post("http://pi.hole/api/domains/deny/regex").mock(
        return_value=httpx.Response(
            201,
            json={
                "domains": [],
                "processed": {
                    "errors": [{"item": "[bad", "error": "Invalid regular expression"}]
                },
            },
        )
    )
    with pytest.raises(PiHoleError, match="Invalid regular expression"):
        client.add_domains("deny", "regex", "[bad", groups=[1])
