"""Las pruebas usan un PostgreSQL real y desechable: TEST_DATABASE_URL. Se borra su contenido."""

import os
from datetime import datetime, time, timedelta

import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.exit("Define TEST_DATABASE_URL con una base desechable.", returncode=2)
os.environ.update(
    DATABASE_URL=TEST_DATABASE_URL, SECRET_KEY="solo-pruebas", APP_ENV="development", DEMO_MODE="0"
)

from flask_migrate import upgrade  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import create_app, schedule  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import CafeTable, Reservation, Role, User  # noqa: E402
from app.passwords import hash_password  # noqa: E402

PASSWORD = "clave-de-prueba"
PASSWORD_HASH = hash_password(PASSWORD)
TABLES = "users, login_sessions, login_throttles, cafe_tables, reservations"


@pytest.fixture(scope="session")
def _app():
    app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False})
    with app.app_context():
        upgrade()  # Prueba también que las migraciones construyen el esquema.
    return app


@pytest.fixture
def app(_app):
    with _app.app_context():
        db.session.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
        db.session.commit()
    _app.config.update(DEMO_MODE=False, WTF_CSRF_ENABLED=False)
    return _app


@pytest.fixture
def add(app):
    def save(row) -> int:
        with app.app_context():
            db.session.add(row)
            db.session.commit()
            return row.id

    return save


@pytest.fixture
def make_user(add):
    def make(name="ana", role=Role.CUSTOMER, **extra) -> int:
        email = f"{name}@prueba.example"
        return add(User(name=name, email=email, role=role, password_hash=PASSWORD_HASH, **extra))

    return make


@pytest.fixture
def make_table(add):
    def make(name="Mesa 1", seats=4, area="Salón", **extra) -> int:
        return add(CafeTable(name=name, seats=seats, area=area, **extra))

    return make


def tomorrow(hour=10, minute=0) -> datetime:
    return schedule.at(schedule.now().date() + timedelta(days=1), time(hour, minute))


@pytest.fixture
def make_reservation(add):
    def make(user_id, table_id=1, start=None, **extra) -> int:
        start = start or tomorrow()
        data = {"guest_name": "Ana", "party_size": 2, "ends_at": start + schedule.STAY} | extra
        return add(Reservation(user_id=user_id, table_id=table_id, starts_at=start, **data))

    return make


@pytest.fixture
def login(app):
    def enter(name, password=PASSWORD):
        client = app.test_client()
        data = {"email": f"{name}@prueba.example", "password": password}
        assert client.post("/entrar", data=data).status_code == 302
        return client

    return enter


@pytest.fixture
def ana(make_user, login):
    make_user("ana")
    return login("ana")


@pytest.fixture
def admin(make_user, login):
    make_user("jefa", Role.ADMIN)
    return login("jefa")


@pytest.fixture
def query(app):
    def run(statement):
        with app.app_context():
            return db.session.scalars(statement).all()

    return run


def booking_url(start=None, people=2, path="/reservar") -> str:
    start = start or tomorrow()
    return f"{path}?fecha={start:%Y-%m-%d}&hora={start:%H:%M}&personas={people}"
