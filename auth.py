"""
Paragon user token generation.

Paragon requires an RS256-signed JWT to authenticate end users.
Generate one server-side and pass it to the frontend (or use it directly
for server-side proxy / ActionKit calls).

Payload:
    sub  — your application's user ID (string)
    iat  — issued-at (epoch seconds)
    exp  — expiry (epoch seconds)
"""

import time

from jose import jwt

from config import settings


def _load_signing_key() -> str:
    """
    Return the PEM private key as a proper string.
    Handles the common case where dotenv stores newlines as literal \\n.
    """
    key = settings.paragon_signing_key
    # Replace literal \n sequences with real newlines (dotenv single-line storage)
    if "\\n" in key:
        key = key.replace("\\n", "\n")
    if not key.strip().startswith("-----"):
        raise ValueError(
            "PARAGON_SIGNING_KEY does not look like a PEM key. "
            "Copy the full RSA private key (including -----BEGIN/END----- lines) "
            "from your Paragon dashboard into .env."
        )
    return key


def create_paragon_token(user_id: str) -> str:
    """Return a signed Paragon user token for *user_id*."""
    now = int(time.time())
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + settings.paragon_token_ttl,
    }
    return jwt.encode(payload, _load_signing_key(), algorithm="RS256")
