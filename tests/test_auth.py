from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.auth import safe_next
from app.extensions import db
from app.models import LoginSession, LoginThrottle, Role, User
from app.passwords import hash_password, matches
from app.sessions import COOKIE, device_name
from app.throttle import wait_after
from tests.conftest import PASSWORD

NEW = {"name": "Beto", "email": " Beto@Prueba.example ", "password": "clave-de-beto"}


def attempt(client, email="ana@prueba.example", password=PASSWORD):
    return client.post("/entrar", data={"email": email, "password": password})


def test_password_is_stored_as_salted_hash(make_user, query):
    make_user()
    stored = query(select(User.password_hash))[0]
    assert stored.startswith("scrypt:") and PASSWORD not in stored
    assert hash_password(PASSWORD) != stored
    assert matches(PASSWORD, stored)
    assert not matches("esta cuenta no existe", None)


def test_signup_creates_a_customer_and_opens_session(app, query):
    client = app.test_client()
    # Aunque alguien agregue el rol al formulario, la cuenta nace como cliente.
    assert client.post("/crear-cuenta", data=NEW | {"role": "admin"}).location == "/reservar"
    person = query(select(User))[0]
    assert (person.email, person.role) == ("beto@prueba.example", Role.CUSTOMER)
    assert client.get("/").status_code == 200


@pytest.mark.parametrize(
    "change", [{"email": "sin-arroba"}, {"email": "a@b"}, {"password": "corta"}, {"name": "  "}]
)
def test_invalid_signups_are_rejected(app, query, change):
    response = app.test_client().post("/crear-cuenta", data=NEW | change)
    assert response.status_code == 200 and "field-error" in response.text
    assert query(select(User)) == []


def test_repeated_email_is_explained(app, make_user):
    make_user("beto")
    assert "Ya hay una cuenta" in app.test_client().post("/crear-cuenta", data=NEW).text


@pytest.mark.parametrize("email", ["ana@prueba.example", "nadie@prueba.example", "a\x00b"])
def test_wrong_credentials_get_the_same_answer(app, make_user, email):
    make_user()
    response = attempt(app.test_client(), email, "otra-clave")
    assert response.status_code == 401 and "no son correctos" in response.text


def test_wait_grows_with_each_failure():
    waits = [wait_after(count).total_seconds() for count in (1, 4, 5, 6, 7, 50)]
    assert waits == [0, 0, 30, 60, 120, 900]


def test_failures_block_and_then_expire(app, make_user, query):
    make_user()
    client = app.test_client()
    for _ in range(5):
        assert attempt(client, password="mala").status_code == 401
    assert attempt(client).status_code == 429
    with app.app_context():
        earlier = datetime.now(UTC) - timedelta(seconds=31)
        db.session.execute(update(LoginThrottle).values(last_failure_at=earlier))
        db.session.commit()
    assert attempt(client).status_code == 302
    assert query(select(LoginThrottle)) == []


def test_cookie_is_protected_and_database_only_has_its_hash(app, make_user, query):
    make_user()
    app.config["SESSION_COOKIE_SECURE"] = True
    try:
        response = attempt(app.test_client())
    finally:
        app.config["SESSION_COOKIE_SECURE"] = False
    cookie = next(c for c in response.headers.getlist("Set-Cookie") if c.startswith(COOKIE))
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie
    token = cookie.split(";")[0].split("=", 1)[1]
    assert query(select(LoginSession.token_hash)) != [token]


def test_logout_kills_the_session_on_the_server(app, ana, query):
    token = ana.get_cookie(COOKIE).value
    assert ana.get("/salir").status_code == 405
    ana.post("/salir")
    assert query(select(LoginSession)) == []
    thief = app.test_client()
    thief.set_cookie(COOKIE, token)
    assert thief.get("/").status_code == 302


def test_expired_session_is_ignored(app, ana):
    with app.app_context():
        db.session.execute(update(LoginSession).values(expires_at=datetime.now(UTC)))
        db.session.commit()
    assert ana.get("/").status_code == 302


def test_changing_password_closes_other_devices(ana, login):
    other = login("ana")
    data = {"current": PASSWORD, "new": "clave-nueva-123", "repeat": "clave-nueva-123"}
    assert "no es tu contraseña" in ana.post("/mi-cuenta", data=data | {"current": "x"}).text
    assert ana.post("/mi-cuenta", data=data).status_code == 302
    assert ana.get("/").status_code == 200
    assert other.get("/").status_code == 302
    login("ana", "clave-nueva-123")


def test_devices_are_listed_and_can_be_closed(ana, login):
    other = login("ana")
    assert ana.get("/mi-cuenta").text.count("Navegador en otro sistema") == 2
    ana.post("/mi-cuenta/cerrar-otras")
    assert ana.get("/").status_code == 200 and other.get("/").status_code == 302


def test_device_names():
    assert device_name("Mozilla/5.0 (Windows NT 10.0) Chrome/140 Safari/537") == "Chrome en Windows"
    assert device_name("Mozilla/5.0 (iPhone; Mac OS X) Version/19 Safari/6") == "Safari en iPhone"


def test_next_never_leaves_the_site(app):
    with app.test_request_context():
        assert safe_next("/reservar?personas=2") == "/reservar?personas=2"
        for bad in ["https://malo.com", "//malo.com", "/\\malo.com", "/\t/malo.com", "malo", None]:
            assert safe_next(bad) == "/"


def test_forms_without_csrf_token_are_rejected(app, make_user):
    make_user()
    app.config["WTF_CSRF_ENABLED"] = True
    assert attempt(app.test_client()).status_code == 400
