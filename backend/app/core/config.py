from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional


class Settings:
    def __init__(self) -> None:
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./studymate.db")
        self.gemini_api_key = os.getenv("GEMINI_API_KEY")
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.firebase_web_api_key = os.getenv("FIREBASE_WEB_API_KEY")
        self.firebase_project_id = os.getenv("FIREBASE_PROJECT_ID")
        self.firebase_storage_bucket = os.getenv("FIREBASE_STORAGE_BUCKET")
        self.firebase_service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
        self.firebase_service_account_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")
        self.frontend_url = os.getenv("FRONTEND_URL")
        self.max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "15"))
        self.auth_mode = os.getenv("AUTH_MODE", "firebase").strip().lower()
        self.local_jwt_secret = os.getenv("LOCAL_JWT_SECRET")
        self.MAX_UPLOAD_MB = self.max_upload_mb

    @property
    def firebase_configured(self) -> bool:
        return bool(self.firebase_project_id or self.firebase_service_account_json or self.firebase_service_account_path)

    @property
    def firebase_storage_configured(self) -> bool:
        return bool(self.firebase_storage_bucket and self.firebase_configured)

    @property
    def firebase_service_account(self) -> Optional[dict]:
        raw = self.firebase_service_account_json
        if not raw:
            return None
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else None
        except (TypeError, json.JSONDecodeError):
            return None

    @property
    def firebase_credentials_path(self) -> Optional[str]:
        if not self.firebase_service_account_path:
            return None
        path = Path(self.firebase_service_account_path).expanduser()
        return str(path) if path.is_file() else None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

