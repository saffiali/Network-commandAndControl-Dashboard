"""Dependency container and local Admin PIN/Password authentication guards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Cookie, Depends, Header, HTTPException, Request, status

from app.core.config import Settings
from app.core.security import (
    LocalCipher,
    hash_secret,
    load_or_create_master_secret,
    verify_secret,
)
from app.db.sqlite import LocalStore
from app.pihole.client import PiHoleV6Client
from app.pihole.demo_adapter import DemoPiHoleClient
from app.services.policy_engine import ParentalPolicyEngine


SESSION_COOKIE_NAME = "ncc_session"
SETTING_ADMIN_HASH = "admin_password_hash"
SETTING_PIHOLE_URL = "pihole_base_url"
SETTING_PIHOLE_PASS_ENC = "pihole_password_enc"
SETTING_DEMO_MODE = "pihole_demo_mode"


@dataclass
class AppContainer:
    """Isolated per-app runtime container (avoids mutable module-level globals)."""

    settings: Settings
    store: LocalStore
    cipher: LocalCipher
    pihole: PiHoleV6Client | DemoPiHoleClient
    policy_engine: ParentalPolicyEngine

    @property
    def is_demo_mode(self) -> bool:
        return bool(getattr(self.pihole, "is_demo", False))

    def is_admin_configured(self) -> bool:
        return bool(self.store.get_setting(SETTING_ADMIN_HASH))

    def set_admin_password(self, raw_password: str) -> None:
        cleaned = raw_password.strip()
        if len(cleaned) < 4:
            raise ValueError("Admin PIN/password must be at least 4 characters.")
        self.store.set_setting(SETTING_ADMIN_HASH, hash_secret(cleaned))

    def verify_admin_password(self, raw_password: str) -> bool:
        stored = self.store.get_setting(SETTING_ADMIN_HASH)
        if not stored:
            return False
        return verify_secret(raw_password.strip(), stored)

    def get_saved_live_url(self) -> str:
        return self.store.get_setting(SETTING_PIHOLE_URL) or self.settings.pihole_base_url

    def save_pihole_credentials(self, base_url: str, password: str) -> None:
        self.pihole.logout()
        live_client = PiHoleV6Client(
            base_url=base_url,
            password=password,
            timeout_seconds=self.settings.pihole_timeout_seconds,
            verify_tls=self.settings.pihole_verify_tls,
        )
        self.pihole = live_client
        self.policy_engine.pihole = live_client
        self.store.set_setting(SETTING_DEMO_MODE, "false")
        self.store.set_setting(SETTING_PIHOLE_URL, live_client.base_url)
        self.store.set_setting(SETTING_PIHOLE_PASS_ENC, self.cipher.encrypt(password))

    def set_demo_mode(self, enabled: bool) -> None:
        self.pihole.logout()
        if enabled:
            demo_client = DemoPiHoleClient()
            self.pihole = demo_client
            self.policy_engine.pihole = demo_client
            self.store.set_setting(SETTING_DEMO_MODE, "true")
            # Seed friendly demo profiles if none exist yet
            if not self.store.list_device_profiles():
                self.store.upsert_device_profile(
                    "aa:bb:cc:10:01:01", "Kids iPad", "Kids", "tablet", "Maya"
                )
                self.store.upsert_device_profile(
                    "aa:bb:cc:10:02:02", "Teen Phone", "Teen", "phone", "Alex"
                )
                self.store.upsert_device_profile(
                    "aa:bb:cc:10:03:03", "Study Laptop", "Adult", "laptop", "Home Office"
                )
                self.store.upsert_device_profile(
                    "aa:bb:cc:10:04:04", "Living Room Console", "Kids", "console", "Living Room"
                )
                self.store.upsert_device_profile(
                    "aa:bb:cc:10:05:05", "Family Smart TV", "Adult", "tv", "Living Room"
                )
                self.store.upsert_device_profile(
                    "aa:bb:cc:10:06:06", "Smart Thermostat", "IoT", "iot", "Hallway"
                )
        else:
            saved_url = self.get_saved_live_url()
            enc_pass = self.store.get_setting(SETTING_PIHOLE_PASS_ENC)
            resolved_pass = (
                self.cipher.decrypt(enc_pass)
                if enc_pass
                else self.settings.pihole_password
            )
            live_client = PiHoleV6Client(
                base_url=saved_url,
                password=resolved_pass,
                timeout_seconds=self.settings.pihole_timeout_seconds,
                verify_tls=self.settings.pihole_verify_tls,
            )
            self.pihole = live_client
            self.policy_engine.pihole = live_client
            self.store.set_setting(SETTING_DEMO_MODE, "false")


def build_container(settings: Settings) -> AppContainer:
    """Create and wire LocalStore, LocalCipher, Pi-hole client, and PolicyEngine."""
    store = LocalStore(settings.sqlite_path)
    master_secret = load_or_create_master_secret(
        settings.session_secret_key,
        settings.sqlite_path.parent,
    )
    cipher = LocalCipher(master_secret)

    if settings.dashboard_admin_password.strip() and not store.get_setting(
        SETTING_ADMIN_HASH
    ):
        store.set_setting(
            SETTING_ADMIN_HASH,
            hash_secret(settings.dashboard_admin_password.strip()),
        )

    saved_demo = store.get_setting(SETTING_DEMO_MODE)
    use_demo = (
        saved_demo == "true"
        if saved_demo is not None
        else bool(settings.pihole_demo_mode)
    )

    if use_demo:
        pihole: PiHoleV6Client | DemoPiHoleClient = DemoPiHoleClient()
    else:
        saved_url = store.get_setting(SETTING_PIHOLE_URL) or settings.pihole_base_url
        enc_pass = store.get_setting(SETTING_PIHOLE_PASS_ENC)
        resolved_pass = (
            cipher.decrypt(enc_pass) if enc_pass else settings.pihole_password
        )
        pihole = PiHoleV6Client(
            base_url=saved_url,
            password=resolved_pass,
            timeout_seconds=settings.pihole_timeout_seconds,
            verify_tls=settings.pihole_verify_tls,
        )

    policy_engine = ParentalPolicyEngine(pihole=pihole, store=store)
    container = AppContainer(
        settings=settings,
        store=store,
        cipher=cipher,
        pihole=pihole,
        policy_engine=policy_engine,
    )
    if use_demo:
        container.set_demo_mode(True)
    return container


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def extract_session_claims(
    container: AppContainer,
    cookie_token: str | None,
    authorization: str | None,
) -> dict[str, Any] | None:
    if authorization and authorization.lower().startswith("bearer "):
        bearer_tok = authorization[7:].strip()
        if bearer_tok:
            claims = container.cipher.verify_session_token(bearer_tok)
            if claims is not None:
                return claims
    if cookie_token and cookie_token.strip():
        return container.cipher.verify_session_token(cookie_token.strip())
    return None


def require_admin(
    container: AppContainer = Depends(get_container),
    ncc_session: str | None = Cookie(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Enforce Dashboard Admin PIN/Password authentication on protected routes."""
    if not container.is_admin_configured():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial dashboard setup is required before accessing admin endpoints.",
        )
    claims = extract_session_claims(container, ncc_session, authorization)
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Dashboard session locked or expired. Please enter your Admin PIN/password.",
        )
    return claims
