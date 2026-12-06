"""Password hashing, signed session tokens, and local secret encryption."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


PBKDF2_ITERATIONS = 310_000


def hash_secret(plain_secret: str) -> str:
    """Create a salted PBKDF2-HMAC-SHA256 password/PIN digest."""
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        plain_secret.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_secret(plain_secret: str, encoded_hash: str) -> bool:
    """Verify a plaintext password/PIN against an encoded PBKDF2 hash in constant time."""
    try:
        scheme, iter_str, salt_hex, digest_hex = encoded_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        plain_secret.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


class LocalCipher:
    """Encrypts and decrypts local credentials (e.g. Pi-hole password) at rest."""

    def __init__(self, master_secret: str) -> None:
        key_bytes = hashlib.sha256(master_secret.encode("utf-8")).digest()
        fernet_key = base64.urlsafe_b64encode(key_bytes)
        self._fernet = Fernet(fernet_key)
        self._signing_key = key_bytes

    def encrypt(self, plaintext: str) -> str:
        if plaintext == "":
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        if not token:
            return ""
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken:
            return ""

    def create_session_token(self, subject: str, ttl_seconds: int = 86400) -> str:
        """Issue an HMAC-SHA256 signed session token."""
        now = int(time.time())
        payload = {
            "sub": subject,
            "iat": now,
            "exp": now + ttl_seconds,
            "nonce": secrets.token_hex(8),
        }
        body = base64.urlsafe_b64encode(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        ).decode("ascii")
        sig = hmac.new(self._signing_key, body.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{body}.{sig}"

    def verify_session_token(self, token: str) -> dict[str, Any] | None:
        """Validate token signature and expiration."""
        if not token or "." not in token:
            return None
        body, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(
            self._signing_key, body.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        try:
            raw = base64.urlsafe_b64decode(body.encode("ascii"))
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            return None
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload


def load_or_create_master_secret(explicit_secret: str, data_dir: Path) -> str:
    """Resolve explicit SESSION_SECRET_KEY or persist a machine-local key file."""
    if explicit_secret.strip():
        return explicit_secret.strip()
    data_dir.mkdir(parents=True, exist_ok=True)
    key_file = data_dir / ".master_key"
    if key_file.exists():
        existing = key_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    generated = secrets.token_urlsafe(48)
    key_file.write_text(generated, encoding="utf-8")
    try:
        key_file.chmod(0o600)
    except OSError:
        pass
    return generated
