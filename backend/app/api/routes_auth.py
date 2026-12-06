"""Authentication, first-run onboarding, demo sandbox toggle, and Pi-hole v6 settings endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.api.deps import (
    SESSION_COOKIE_NAME,
    AppContainer,
    extract_session_claims,
    get_container,
    require_admin,
)
from app.pihole.client import PiHoleV6Client
from app.pihole.exceptions import PiHoleError


router = APIRouter(tags=["auth-and-settings"])


class InitialSetupRequest(BaseModel):
    admin_password: str = Field(min_length=4, max_length=128)
    pihole_base_url: str = Field(default="http://pi.hole")
    pihole_password: str = Field(default="")
    demo_mode: bool = False


class LoginRequest(BaseModel):
    admin_password: str = Field(min_length=1, max_length=128)


class ChangeAdminPasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=4, max_length=128)


class PiHoleConnectionPayload(BaseModel):
    base_url: str = Field(default="http://pi.hole")
    password: str = Field(default="")


class DemoModePayload(BaseModel):
    enabled: bool


def _attach_session_cookie(response: Response, container: AppContainer) -> str:
    token = container.cipher.create_session_token(
        subject="admin",
        ttl_seconds=container.settings.session_ttl_seconds,
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=container.settings.session_ttl_seconds,
        path="/",
    )
    return token


@router.get("/api/v1/auth/status")
def get_auth_status(
    container: AppContainer = Depends(get_container),
    ncc_session: str | None = Cookie(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    setup_required = not container.is_admin_configured()
    claims = (
        None
        if setup_required
        else extract_session_claims(container, ncc_session, authorization)
    )
    return {
        "setup_required": setup_required,
        "authenticated": claims is not None,
        "pihole_base_url": container.get_saved_live_url(),
        "pihole_configured": container.pihole.has_password,
        "demo_mode": container.is_demo_mode,
    }


@router.post("/api/v1/auth/setup")
def complete_initial_setup(
    payload: InitialSetupRequest,
    response: Response,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    if container.is_admin_configured():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin PIN/password is already configured. Please log in instead.",
        )

    pihole_status: dict[str, Any] | None = None
    if payload.demo_mode:
        container.set_demo_mode(True)
        pihole_status = container.pihole.check_connection()
    elif payload.pihole_base_url.strip():
        probe = PiHoleV6Client(
            base_url=payload.pihole_base_url,
            password=payload.pihole_password,
            timeout_seconds=container.settings.pihole_timeout_seconds,
            verify_tls=container.settings.pihole_verify_tls,
        )
        try:
            if payload.pihole_password:
                pihole_status = probe.check_connection()
                container.save_pihole_credentials(
                    base_url=payload.pihole_base_url,
                    password=payload.pihole_password,
                )
            elif not container.pihole.has_password:
                container.save_pihole_credentials(
                    base_url=payload.pihole_base_url,
                    password="",
                )
        finally:
            probe.logout()

    container.set_admin_password(payload.admin_password)
    token = _attach_session_cookie(response, container)
    return {
        "authenticated": True,
        "token": token,
        "pihole_base_url": container.get_saved_live_url(),
        "pihole_configured": container.pihole.has_password,
        "demo_mode": container.is_demo_mode,
        "pihole_status": pihole_status,
    }


@router.post("/api/v1/auth/login")
def login_admin(
    payload: LoginRequest,
    response: Response,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    if not container.is_admin_configured():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Initial setup has not been completed yet.",
        )
    if not container.verify_admin_password(payload.admin_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Admin PIN or password.",
        )
    token = _attach_session_cookie(response, container)
    return {
        "authenticated": True,
        "token": token,
        "pihole_base_url": container.get_saved_live_url(),
        "pihole_configured": container.pihole.has_password,
        "demo_mode": container.is_demo_mode,
    }


@router.post("/api/v1/auth/logout")
def logout_admin(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False}


@router.post("/api/v1/settings/admin-password")
def rotate_admin_password(
    payload: ChangeAdminPasswordRequest,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, bool]:
    if not container.verify_admin_password(payload.current_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current Admin PIN/password is incorrect.",
        )
    container.set_admin_password(payload.new_password)
    return {"updated": True}


@router.get("/api/v1/settings/pihole")
def get_pihole_settings(
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "base_url": container.get_saved_live_url(),
        "has_password": container.pihole.has_password,
        "demo_mode": container.is_demo_mode,
        "connected": False,
        "error": None,
    }
    try:
        status_info = container.pihole.check_connection()
        result.update(status_info)
        if container.is_demo_mode:
            result["base_url"] = container.get_saved_live_url()
    except PiHoleError as exc:
        result["error"] = exc.message
    return result


@router.post("/api/v1/settings/pihole/test")
def test_pihole_connection(
    payload: PiHoleConnectionPayload,
    container: AppContainer = Depends(get_container),
    ncc_session: str | None = Cookie(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    if container.is_admin_configured():
        claims = extract_session_claims(container, ncc_session, authorization)
        if claims is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to test Pi-hole connection.",
            )

    effective_password = payload.password
    if (
        not effective_password
        and not container.is_demo_mode
        and payload.base_url.rstrip("/") == container.pihole.base_url
    ):
        return container.pihole.check_connection()

    probe = PiHoleV6Client(
        base_url=payload.base_url,
        password=effective_password,
        timeout_seconds=container.settings.pihole_timeout_seconds,
        verify_tls=container.settings.pihole_verify_tls,
    )
    try:
        return probe.check_connection()
    finally:
        probe.logout()


@router.put("/api/v1/settings/pihole")
def update_pihole_settings(
    payload: PiHoleConnectionPayload,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    probe = PiHoleV6Client(
        base_url=payload.base_url,
        password=payload.password,
        timeout_seconds=container.settings.pihole_timeout_seconds,
        verify_tls=container.settings.pihole_verify_tls,
    )
    try:
        status_info = probe.check_connection()
    finally:
        probe.logout()

    container.save_pihole_credentials(
        base_url=payload.base_url,
        password=payload.password,
    )
    return {**status_info, "demo_mode": False}


@router.post("/api/v1/settings/demo-mode")
def toggle_demo_mode(
    payload: DemoModePayload,
    container: AppContainer = Depends(get_container),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    container.set_demo_mode(payload.enabled)
    return {
        "demo_mode": container.is_demo_mode,
        "base_url": container.get_saved_live_url(),
    }
