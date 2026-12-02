"""Reads the session cookie set by the hub login service (hub/server/auth.mjs).

The token is base64url(payload).base64url(HMAC-SHA256(AUTH_SECRET, payload)); AUTH_SECRET
must be the same value the hub uses.
"""
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Optional

from fastapi import Request

COOKIE = "hub_session"
USER_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")  # a UUID; also safe to use inside a database name


@dataclass(frozen=True)
class SessionUser:
    user_id: str
    first: bool  # the first account created; owns everything saved before login existed


def _b64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def session_user(request: Request) -> Optional[SessionUser]:
    """The signed-in user, or None when the cookie is missing, forged or expired."""
    secret = os.environ.get("AUTH_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("AUTH_SECRET is not set (see backend/.env.example)")
    token = request.cookies.get(COOKIE)
    if not token or token.count(".") != 1:
        return None
    payload, signature = token.split(".")
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest()
    try:
        if not hmac.compare_digest(_b64url(signature), expected):
            return None
        data = json.loads(_b64url(payload))
    except (ValueError, binascii.Error):
        return None
    user_id = data.get("sub")
    if not isinstance(data.get("exp"), (int, float)) or data["exp"] < time.time():
        return None
    if not isinstance(user_id, str) or not USER_ID.fullmatch(user_id):
        return None
    return SessionUser(user_id=user_id, first=data.get("first") is True)
