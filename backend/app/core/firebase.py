from __future__ import annotations

import mimetypes
from typing import Any

from app.core.config import get_settings

_firebase_app = None


def _initialize_firebase():
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    try:
        import firebase_admin
        from firebase_admin import credentials
    except ImportError:
        return None
    settings = get_settings()
    if not settings.firebase_configured:
        return None
    try:
        if settings.firebase_credentials_path:
            credential = credentials.Certificate(settings.firebase_credentials_path)
        elif settings.firebase_service_account:
            credential = credentials.Certificate(settings.firebase_service_account)
        else:
            credential = credentials.ApplicationDefault()
        _firebase_app = firebase_admin.initialize_app(
            credential,
            {"projectId": settings.firebase_project_id} if settings.firebase_project_id else None,
        )
        return _firebase_app
    except Exception:
        return None


def get_firestore_client():
    app = _initialize_firebase()
    if app is None:
        return None
    try:
        from firebase_admin import firestore
        return firestore.client(app=app)
    except Exception:
        return None


def upload_pdf_to_storage(user_id: str, filename: str, data: bytes) -> str:
    settings = get_settings()
    if not settings.firebase_storage_configured:
        raise RuntimeError("Firebase Storage is not configured")
    app = _initialize_firebase()
    if app is None:
        raise RuntimeError("Firebase Admin is not configured")
    try:
        from firebase_admin import storage
        bucket = storage.bucket(settings.firebase_storage_bucket, app=app)
        safe_name = filename.replace("\\", "/").split("/")[-1]
        path = f"users/{user_id}/syllabus/{safe_name}"
        blob = bucket.blob(path)
        blob.upload_from_string(data, content_type=mimetypes.guess_type(filename)[0] or "application/pdf")
        return path
    except Exception as exc:
        raise RuntimeError("PDF upload failed") from exc

