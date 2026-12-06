"""Thread-safe Pi-hole v6 FTL REST API client with X-FTL-SID session management."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.logging import get_logger
from app.pihole.exceptions import (
    PiHoleAuthError,
    PiHoleError,
    PiHoleNotConfiguredError,
    PiHoleTransientError,
)


logger = get_logger("app.pihole.client")


def _normalize_base_url(url: str) -> str:
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith("/api"):
        cleaned = cleaned[:-4]
    if cleaned.endswith("/admin"):
        cleaned = cleaned[:-6]
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"http://{cleaned}"
    return cleaned


class PiHoleV6Client:
    """
    Thread-safe client for Pi-hole v6 FTL REST API (/api/*).

    Following swe_best_practices:
    - Never shares a mutable socket pool across threads without isolation; each call opens
      a thread-confined httpx.Client while sharing only a lock-protected SID state.
    - Uses tenacity exponential backoff for transient network/5xx errors.
    - Gracefully deletes its active session on shutdown/credential rotation so Pi-hole v6's
      webserver.api.max_sessions pool is never exhausted.
    """

    is_demo: bool = False

    def __init__(
        self,
        base_url: str = "http://pi.hole",
        password: str = "",
        timeout_seconds: float = 8.0,
        verify_tls: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._base_url = _normalize_base_url(base_url)
        self._password = password
        self._timeout = timeout_seconds
        self._verify_tls = verify_tls

        self._sid: str | None = None
        self._csrf: str | None = None
        self._sid_expires_at: float = 0.0
        self._passwordless_ok: bool = False

    @property
    def base_url(self) -> str:
        with self._lock:
            return self._base_url

    @property
    def has_password(self) -> bool:
        with self._lock:
            return bool(self._password)

    def update_credentials(self, base_url: str, password: str) -> None:
        """Rotate target Pi-hole URL or password, closing any prior session."""
        self.logout()
        with self._lock:
            self._base_url = _normalize_base_url(base_url)
            self._password = password
            self._sid = None
            self._csrf = None
            self._sid_expires_at = 0.0
            self._passwordless_ok = False

    def _new_http_client(self) -> httpx.Client:
        """Create a thread-confined HTTP client instance."""
        return httpx.Client(
            base_url=self.base_url,
            timeout=self._timeout,
            verify=self._verify_tls,
            follow_redirects=True,
        )

    def authenticate(self, force: bool = False) -> str | None:
        """Obtain or reuse a valid X-FTL-SID session token from /api/auth."""
        with self._lock:
            now = time.time()
            if (
                not force
                and self._sid
                and now < (self._sid_expires_at - 30.0)
            ):
                return self._sid
            if not force and self._passwordless_ok:
                return None

            base_url = self._base_url
            password = self._password

        with self._new_http_client() as client:
            if not password:
                # Check whether this Pi-hole allows passwordless API access
                try:
                    probe = client.get("/api/auth")
                except (httpx.TransportError, httpx.TimeoutException) as exc:
                    raise PiHoleTransientError(
                        f"Cannot reach Pi-hole at {base_url}: {exc}"
                    ) from exc

                if probe.status_code == 200:
                    data = probe.json()
                    session = data.get("session") or {}
                    if session.get("valid"):
                        with self._lock:
                            self._sid = session.get("sid")
                            self._csrf = session.get("csrf")
                            validity = float(session.get("validity") or 1800)
                            self._sid_expires_at = time.time() + max(validity, 60.0)
                            self._passwordless_ok = self._sid is None
                        return self._sid
                raise PiHoleNotConfiguredError(
                    f"Pi-hole at {base_url} requires authentication. Please configure your Pi-hole password."
                )

            try:
                resp = client.post(
                    "/api/auth",
                    json={"password": password},
                    headers={"Accept": "application/json"},
                )
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                raise PiHoleTransientError(
                    f"Failed connecting to Pi-hole at {base_url}: {exc}"
                ) from exc

            if resp.status_code in (401, 403):
                detail = self._extract_error_message(resp) or "Invalid Pi-hole password"
                raise PiHoleAuthError(f"Pi-hole rejected credentials: {detail}")
            if resp.status_code == 429 or resp.status_code >= 500:
                raise PiHoleTransientError(
                    f"Pi-hole temporary status {resp.status_code} during auth",
                    status_code=resp.status_code,
                )
            if resp.status_code >= 400:
                detail = self._extract_error_message(resp) or f"HTTP {resp.status_code}"
                raise PiHoleError(f"Pi-hole auth failed: {detail}", resp.status_code)

            payload = resp.json()
            session = payload.get("session") or {}
            if not session.get("valid"):
                msg = session.get("message") or "Invalid password or TOTP required"
                raise PiHoleAuthError(f"Pi-hole session invalid: {msg}")

            sid = session.get("sid")
            csrf = session.get("csrf")
            validity = float(session.get("validity") or 1800)

            with self._lock:
                self._sid = sid
                self._csrf = csrf
                self._sid_expires_at = time.time() + max(validity, 60.0)
                self._passwordless_ok = sid is None

            logger.info(
                "Authenticated with Pi-hole v6 API",
                extra={"context": {"base_url": base_url, "validity_s": validity}},
            )
            return sid

    def logout(self) -> None:
        """Explicitly release active Pi-hole v6 API session slot."""
        with self._lock:
            sid = self._sid
            self._sid = None
            self._csrf = None
            self._sid_expires_at = 0.0
        if not sid:
            return
        try:
            with self._new_http_client() as client:
                client.delete(
                    "/api/auth",
                    headers={"X-FTL-SID": sid, "sid": sid},
                )
                logger.info("Closed Pi-hole v6 API session cleanly")
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Could not cleanly delete Pi-hole session during logout",
                extra={"context": {"error": str(exc)}},
            )

    @staticmethod
    def _raise_if_processed_errors(data: dict[str, Any], context: str) -> None:
        processed = data.get("processed")
        if not isinstance(processed, dict):
            return
        errors = processed.get("errors") or []
        real_errors = [
            e
            for e in errors
            if isinstance(e, dict)
            and "already present" not in str(e.get("error") or "").lower()
            and "unique constraint" not in str(e.get("error") or "").lower()
        ]
        if real_errors:
            summary = "; ".join(
                f"{e.get('item')}: {e.get('error')}" for e in real_errors
            )
            raise PiHoleError(f"Pi-hole rejected {context}: {summary}", status_code=400)

    @staticmethod
    def _extract_error_message(resp: httpx.Response) -> str:
        try:
            body = resp.json()
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict):
                    msg = err.get("message") or err.get("key") or ""
                    hint = err.get("hint")
                    return f"{msg} ({hint})" if hint else str(msg)
                session = body.get("session")
                if isinstance(session, dict) and session.get("message"):
                    return str(session["message"])
        except Exception:  # noqa: BLE001
            pass
        return resp.text[:200].strip()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.3, min=0.3, max=3.0),
        retry=retry_if_exception_type(PiHoleTransientError),
    )
    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an authenticated Pi-hole v6 REST API call with automatic 401 SID refresh."""
        sid = self.authenticate(force=False)
        resp = self._send_once(method, path, sid=sid, params=params, json_body=json_body)

        if resp.status_code == 401:
            logger.info("Pi-hole SID expired; refreshing session automatically")
            sid = self.authenticate(force=True)
            resp = self._send_once(
                method, path, sid=sid, params=params, json_body=json_body
            )

        if resp.status_code == 401:
            raise PiHoleAuthError()
        if resp.status_code in (429, 502, 503, 504):
            raise PiHoleTransientError(
                f"Pi-hole returned retryable HTTP {resp.status_code} on {path}",
                status_code=resp.status_code,
            )
        if resp.status_code == 204 or not resp.content:
            return {}
        if resp.status_code >= 400:
            detail = self._extract_error_message(resp)
            raise PiHoleError(
                f"Pi-hole error on {method} {path}: {detail}",
                status_code=resp.status_code,
            )
        return resp.json()

    def _send_once(
        self,
        method: str,
        path: str,
        *,
        sid: str | None,
        params: dict[str, Any] | None,
        json_body: dict[str, Any] | None,
    ) -> httpx.Response:
        headers: dict[str, str] = {"Accept": "application/json"}
        if sid:
            headers["X-FTL-SID"] = sid
            headers["sid"] = sid
        with self._lock:
            if self._csrf:
                headers["X-FTL-CSRF"] = self._csrf
        try:
            with self._new_http_client() as client:
                return client.request(
                    method=method.upper(),
                    url=path,
                    params=params,
                    json=json_body,
                    headers=headers,
                )
        except (httpx.TransportError, httpx.TimeoutException) as exc:
            raise PiHoleTransientError(
                f"Network error calling Pi-hole {method} {path}: {exc}"
            ) from exc

    # --- High-level Typed Pi-hole v6 Endpoints ---

    def check_connection(self) -> dict[str, Any]:
        """Verify credentials and return Pi-hole version and blocking status."""
        start = time.perf_counter()
        self.authenticate(force=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_ver = pool.submit(self.get_version)
            f_blk = pool.submit(self.get_blocking_status)
            version_data = f_ver.result()
            blocking_data = f_blk.result()
        latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
        return {
            "connected": True,
            "base_url": self.base_url,
            "latency_ms": latency_ms,
            "version": version_data.get("version", {}),
            "blocking": blocking_data.get("blocking", "unknown"),
            "timer": blocking_data.get("timer"),
        }

    def get_version(self) -> dict[str, Any]:
        return self.request("GET", "/api/info/version")

    def get_blocking_status(self) -> dict[str, Any]:
        return self.request("GET", "/api/dns/blocking")

    def set_blocking_status(
        self, enabled: bool, timer_seconds: int | None = None
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"blocking": bool(enabled), "timer": timer_seconds}
        return self.request("POST", "/api/dns/blocking", json_body=body)

    def get_summary(self) -> dict[str, Any]:
        return self.request("GET", "/api/stats/summary")

    def get_history(self) -> dict[str, Any]:
        return self.request("GET", "/api/history")

    def get_client_history(self, max_clients: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/history/clients", params={"N": max_clients})

    def get_top_clients(self, count: int = 25, blocked: bool = False) -> dict[str, Any]:
        return self.request(
            "GET",
            "/api/stats/top_clients",
            params={"count": count, "blocked": str(blocked).lower()},
        )

    def get_top_domains(self, count: int = 25, blocked: bool = False) -> dict[str, Any]:
        return self.request(
            "GET",
            "/api/stats/top_domains",
            params={"count": count, "blocked": str(blocked).lower()},
        )

    def get_network_devices(
        self, max_devices: int = 500, max_addresses: int = 10
    ) -> list[dict[str, Any]]:
        data = self.request(
            "GET",
            "/api/network/devices",
            params={"max_devices": max_devices, "max_addresses": max_addresses},
        )
        return list(data.get("devices") or [])

    def get_clients(self) -> list[dict[str, Any]]:
        data = self.request("GET", "/api/clients")
        return list(data.get("clients") or [])

    def create_client(
        self,
        client_identifier: str,
        groups: list[int],
        comment: str = "",
    ) -> dict[str, Any]:
        res = self.request(
            "POST",
            "/api/clients",
            json_body={
                "client": client_identifier,
                "groups": sorted(set(groups)),
                "comment": comment,
            },
        )
        self._raise_if_processed_errors(res, f"create_client({client_identifier})")
        return res

    def update_client(
        self,
        client_identifier: str,
        groups: list[int],
        comment: str = "",
    ) -> dict[str, Any]:
        encoded = quote(client_identifier, safe="")
        res = self.request(
            "PUT",
            f"/api/clients/{encoded}",
            json_body={
                "groups": sorted(set(groups)),
                "comment": comment,
            },
        )
        self._raise_if_processed_errors(res, f"update_client({client_identifier})")
        return res

    def delete_client(self, client_identifier: str) -> None:
        encoded = quote(client_identifier, safe="")
        self.request("DELETE", f"/api/clients/{encoded}")

    def get_groups(self) -> list[dict[str, Any]]:
        data = self.request("GET", "/api/groups")
        return list(data.get("groups") or [])

    def create_group(
        self, name: str, comment: str = "", enabled: bool = True
    ) -> dict[str, Any]:
        res = self.request(
            "POST",
            "/api/groups",
            json_body={"name": name, "comment": comment, "enabled": enabled},
        )
        self._raise_if_processed_errors(res, f"create_group({name})")
        return res

    def get_domains(
        self,
        domain_type: str | None = None,
        kind: str | None = None,
    ) -> list[dict[str, Any]]:
        if domain_type and kind:
            path = f"/api/domains/{domain_type}/{kind}"
        elif domain_type:
            path = f"/api/domains/{domain_type}"
        else:
            path = "/api/domains"
        data = self.request("GET", path)
        return list(data.get("domains") or [])

    def add_domains(
        self,
        domain_type: str,
        kind: str,
        domains: str | list[str],
        groups: list[int],
        comment: str = "",
        enabled: bool = True,
    ) -> dict[str, Any]:
        """Batch-add one or more exact/regex allow/deny domains in a single API request."""
        res = self.request(
            "POST",
            f"/api/domains/{domain_type}/{kind}",
            json_body={
                "domain": domains,
                "groups": sorted(set(groups)),
                "comment": comment,
                "enabled": enabled,
            },
        )
        self._raise_if_processed_errors(res, f"add_domains({domain_type}/{kind})")
        return res

    def update_domain(
        self,
        domain_type: str,
        kind: str,
        domain: str,
        groups: list[int],
        comment: str = "",
        enabled: bool = True,
    ) -> dict[str, Any]:
        encoded = quote(domain, safe="")
        return self.request(
            "PUT",
            f"/api/domains/{domain_type}/{kind}/{encoded}",
            json_body={
                "type": domain_type,
                "kind": kind,
                "groups": sorted(set(groups)),
                "comment": comment,
                "enabled": enabled,
            },
        )

    def delete_domain(self, domain_type: str, kind: str, domain: str) -> None:
        encoded = quote(domain, safe="")
        self.request("DELETE", f"/api/domains/{domain_type}/{kind}/{encoded}")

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
        params: dict[str, Any] = {"length": length}
        if from_ts is not None:
            params["from"] = int(from_ts)
        if until_ts is not None:
            params["until"] = int(until_ts)
        if client_ip:
            params["client_ip"] = client_ip
        if domain:
            params["domain"] = domain
        if upstream:
            params["upstream"] = upstream
        data = self.request("GET", "/api/queries", params=params)
        return list(data.get("queries") or [])

    def fetch_parallel_snapshot(self, query_limit: int = 1500) -> dict[str, Any]:
        """
        Fetch core Pi-hole v6 datasets concurrently via ThreadPoolExecutor
        after ensuring a valid session token once up front.
        """
        self.authenticate(force=False)
        now = time.time()
        day_ago = now - 86400

        tasks: dict[str, Any] = {
            "summary": (self.get_summary, ()),
            "blocking": (self.get_blocking_status, ()),
            "history": (self.get_history, ()),
            "devices": (self.get_network_devices, ()),
            "clients": (self.get_clients, ()),
            "groups": (self.get_groups, ()),
            "domains": (self.get_domains, ()),
            "queries": (
                lambda: self.get_queries(length=query_limit, from_ts=day_ago),
                (),
            ),
        }

        results: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=6) as executor:
            futures = {
                name: executor.submit(fn, *args)
                for name, (fn, args) in tasks.items()
            }
            for name, fut in futures.items():
                results[name] = fut.result()
        return results
