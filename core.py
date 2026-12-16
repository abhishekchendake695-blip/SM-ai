from __future__ import annotations
"""Configuration, password/JWT helpers and FastAPI dependencies."""
"""Application configuration loaded from environment variables / .env file."""
import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- application ---
    app_name: str = "SmartAttend AI"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = True
    api_prefix: str = "/api"

    # --- security ---
    # Leave blank to auto-generate and persist a key in storage/.secret_key
    secret_key: str = ""
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    reset_token_expire_minutes: int = 30
    bcrypt_rounds: int = 12

    # --- database ---
    # sqlite:///./smartattend.db  |  postgresql+psycopg2://user:pass@host:5432/smartattend
    database_url: str = f"sqlite:///{BASE_DIR / 'smartattend.db'}"
    sql_echo: bool = False

    # --- cors ---
    # "*" (default) allows any origin. Set a list only if you host the API and UI
    # on different domains and want to restrict access.
    cors_origins: str = "*"

    # --- face recognition ---
    # auto | facenet | deepface | opencv
    embedding_backend: str = "auto"
    recognition_threshold: float = 0.72
    recognition_margin: float = 0.04
    recognition_top_k: int = 3
    min_face_samples: int = 3
    max_faces_per_request: int = 5

    # --- liveness / anti-spoofing heuristics ---
    liveness_enabled: bool = True
    liveness_min_sharpness: float = 45.0
    liveness_min_brightness: float = 45.0
    liveness_max_brightness: float = 215.0
    liveness_min_face_ratio: float = 0.04

    # --- uploads ---
    max_upload_mb: int = 8
    storage_dir: Path = BASE_DIR / "storage"
    models_dir: Path | None = None
    faces_dir: Path | None = None

    # --- ml ---
    ml_test_size: float = 0.3
    ml_random_state: int = 42

    # --- seeding ---
    seed_demo: bool = False
    demo_password: str = "SmartAttend@123"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalise_database_url(cls, v: str) -> str:
        """Render/Heroku give postgres:// or postgresql://; SQLAlchemy needs the psycopg2 driver."""
        v = (v or "").strip()
        if v.startswith("postgres://"):
            v = "postgresql+psycopg2://" + v[len("postgres://"):]
        elif v.startswith("postgresql://"):
            v = "postgresql+psycopg2://" + v[len("postgresql://"):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        raw = (self.cors_origins or "").strip()
        if not raw or raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]

    @property
    def cors_allow_credentials(self) -> bool:
        # browsers reject "*" together with credentials; the API uses bearer tokens
        return self.cors_origin_list != ["*"]

    def ensure_dirs(self) -> None:
        self.storage_dir = Path(self.storage_dir)
        if self.models_dir is None:
            self.models_dir = self.storage_dir / "models"
        if self.faces_dir is None:
            self.faces_dir = self.storage_dir / "faces"
        for d in (self.storage_dir, self.models_dir, self.faces_dir):
            Path(d).mkdir(parents=True, exist_ok=True)


def _persisted_secret_key(storage_dir: Path | None = None) -> str:
    """Generate (once) and reuse a local signing key so zero configuration is required."""
    path = Path(storage_dir or settings_storage_dir()) / ".secret_key"
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    key = secrets.token_hex(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - platform dependent
        pass
    return key


def settings_storage_dir() -> Path:
    raw = os.getenv("STORAGE_DIR", "").strip()
    return Path(raw) if raw else BASE_DIR / "storage"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    if not s.secret_key.strip():
        s.secret_key = _persisted_secret_key(s.storage_dir)
    return s


settings = get_settings()

"""Password hashing and JWT helpers."""
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=settings.bcrypt_rounds)


def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; truncate explicitly to avoid silent errors
    return pwd_context.hash(password[:72])


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain[:72], hashed)
    except ValueError:
        return False


def _create_token(subject: str, expires_minutes: int, token_type: str, extra: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
        "type": token_type,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_access_token(subject: str, role: str) -> str:
    return _create_token(
        subject,
        settings.access_token_expire_minutes,
        "access",
        {"role": role},
    )


def create_reset_token(email: str) -> str:
    return _create_token(email, settings.reset_token_expire_minutes, "password_reset")


def decode_token(token: str, expected_type: Literal["access", "password_reset"] | None = None) -> dict[str, Any]:
    payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    if expected_type and payload.get("type") != expected_type:
        raise JWTError(f"Expected {expected_type} token")
    return payload

