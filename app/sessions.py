"""Sesiones propias, guardadas en PostgreSQL.

El navegador recibe un código al azar en una cookie; la base guarda solo su hash. Así se puede
ver en qué dispositivos hay sesión y cerrar cualquiera desde el servidor.
"""

import hashlib
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    abort,
    after_this_request,
    current_app,
    flash,
    g,
    redirect,
    request,
    url_for,
)
from sqlalchemy import delete, select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import LoginSession, User

COOKIE = "sobremesa_sesion"
LIFETIME = timedelta(days=14)
PUBLIC_ENDPOINTS = {"static", "health"}

BROWSERS = [("Edg", "Edge"), ("OPR", "Opera"), ("Firefox", "Firefox"), ("Chrome", "Chrome")]
SYSTEMS = [("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows")]
SYSTEMS += [("Mac OS", "Mac"), ("Linux", "Linux")]


def _hash(token: str) -> str:
    # SHA-256 basta aquí: el código es largo y al azar, no una contraseña que se pueda adivinar.
    return hashlib.sha256(token.encode()).hexdigest()


def device_name(user_agent: str) -> str:
    def find(options: list[tuple[str, str]], default: str) -> str:
        return next((label for mark, label in options if mark in user_agent), default)

    browser = find(BROWSERS, "Safari" if "Safari" in user_agent else "Navegador")
    return f"{browser} en {find(SYSTEMS, 'otro sistema')}"


def open_session(user: User) -> None:
    """Abre una sesión nueva con un código nuevo y retira la que hubiera en este navegador."""
    if g.login_session:
        db.session.delete(g.login_session)
    now = datetime.now(UTC)
    db.session.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    token = secrets.token_urlsafe(32)
    g.login_session = LoginSession(
        user_id=user.id,
        token_hash=_hash(token),
        device=device_name(request.user_agent.string),
        expires_at=now + LIFETIME,
    )
    db.session.add(g.login_session)
    db.session.commit()
    g.user = user

    @after_this_request
    def send_cookie(response):
        response.set_cookie(
            COOKIE,
            token,
            max_age=LIFETIME,
            httponly=True,
            samesite="Lax",
            secure=current_app.config["SESSION_COOKIE_SECURE"],
        )
        return response


def close_session() -> None:
    db.session.delete(g.login_session)
    db.session.commit()
    g.user = g.login_session = None

    @after_this_request
    def drop_cookie(response):
        response.delete_cookie(COOKIE)
        return response


def close_other_sessions(user: User) -> None:
    """Cierra todas las sesiones de esa persona, menos la que está usando quien lo pide."""
    db.session.execute(
        delete(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.id != g.login_session.id
        )
    )


def load_session() -> None:
    g.user = g.login_session = None
    token = request.cookies.get(COOKIE)
    if not token or request.endpoint in PUBLIC_ENDPOINTS:
        return
    found = db.session.scalar(
        select(LoginSession)
        .options(joinedload(LoginSession.user))
        .where(LoginSession.token_hash == _hash(token), LoginSession.expires_at > datetime.now(UTC))
    )
    if found and found.user.active:
        g.login_session, g.user = found, found.user


def login_required(view: Callable) -> Callable:
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("Entra a tu cuenta para continuar.", "info")
            target = request.full_path.rstrip("?") if request.method == "GET" else None
            return redirect(url_for("auth.login", next=target))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view: Callable) -> Callable:
    """El permiso se comprueba en el servidor; ocultar el botón no protege nada."""

    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not g.user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def init_app(app: Flask) -> None:
    app.before_request(load_session)
    app.context_processor(lambda: {"user": g.get("user")})
