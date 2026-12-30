from __future__ import annotations

from typing import Any

import requests

from app.core.config import get_settings

IDENTITY_TOOLKIT = "https://identitytoolkit.googleapis.com/v1/accounts"


def is_firebase_web_auth_enabled() -> bool:
    return bool(get_settings().firebase_web_api_key)


def _post(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    api_key = get_settings().firebase_web_api_key
    if not api_key:
        raise RuntimeError("Firebase Web Authentication is not configured")
    response = requests.post(
        f"{IDENTITY_TOOLKIT}:{method}?key={api_key}",
        json=payload,
        timeout=15,
    )
    try:
        result = response.json()
    except requests.JSONDecodeError:
        result = {}
    if not response.ok:
        message = result.get("error", {}).get("message", "Firebase authentication failed")
        raise RuntimeError(message)
    return result


def firebase_login_email(email: str, password: str) -> dict[str, Any]:
    return _post("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})


def firebase_register_email(email: str, password: str, display_name: str) -> dict[str, Any]:
    return _post("signUp", {"email": email, "password": password, "displayName": display_name, "returnSecureToken": True})


def firebase_send_password_reset(email: str) -> dict[str, Any]:
    return _post("sendOobCode", {"email": email, "requestType": "PASSWORD_RESET"})

