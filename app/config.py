"""Configuración leída de variables de entorno."""

import os


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Falta la variable de entorno {name}. Revisa .env.example.")
    return value


def normalize_database_url(url: str) -> str:
    """Los proveedores dan `postgres://` o `postgresql://`; SQLAlchemy necesita que se le
    diga que el controlador es psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def load_config() -> dict:
    return {
        "SECRET_KEY": _required("SECRET_KEY"),
        "SQLALCHEMY_DATABASE_URI": normalize_database_url(_required("DATABASE_URL")),
        # Neon duerme tras 5 minutos sin uso y corta las conexiones abiertas: pre_ping
        # comprueba cada conexión antes de usarla y la reemplaza si ya no sirve.
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True, "pool_recycle": 280},
        "DEMO_MODE": os.environ.get("DEMO_MODE", "0") == "1",
        "SESSION_COOKIE_SECURE": os.environ.get("APP_ENV", "production") != "development",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "WTF_I18N_ENABLED": False,
        "MAX_CONTENT_LENGTH": 64 * 1024,
    }
