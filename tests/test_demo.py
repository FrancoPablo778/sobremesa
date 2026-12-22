from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.demo import DEMO_RESERVATIONS, seed_demo
from app.extensions import db
from app.models import CafeTable, Reservation, User
from tests.conftest import tomorrow


@pytest.fixture
def demo(app):
    app.config["DEMO_MODE"] = True
    with app.app_context():
        assert seed_demo()
        assert not seed_demo()
    return app


def enter(app, role):
    client = app.test_client()
    assert client.post(f"/demo/{role}").status_code == 302
    return client


def test_one_click_entry_respects_roles(demo):
    assert enter(demo, "admin").get("/agenda").status_code == 200
    assert enter(demo, "customer").get("/agenda").status_code == 403
    assert demo.test_client().post("/demo/root").status_code == 404


def test_switching_roles_replaces_the_session(demo):
    client = enter(demo, "customer")
    client.post("/demo/admin")
    assert client.get("/agenda").status_code == 200


def test_demo_accounts_cannot_change_accounts_or_see_real_emails(demo, make_user):
    make_user("real")
    client = enter(demo, "admin")
    assert "real@prueba.example" not in client.get("/personas/").text
    assert client.post("/personas/1/editar").status_code == 403
    assert client.post("/mi-cuenta").status_code == 403
    assert client.post("/mi-cuenta/cerrar-otras").status_code == 403
    assert client.get("/mi-cuenta").status_code == 200


def test_signup_is_closed_in_the_demo(demo, query):
    assert demo.test_client().get("/crear-cuenta").status_code == 404
    assert len(query(select(User))) == 2


def test_reset_keeps_real_reservations(demo, make_user, make_reservation, query):
    real = make_reservation(make_user("real"), 1, tomorrow(12))
    client = enter(demo, "admin")
    client.post("/mesas/2/quitar")
    client.post("/demo/restablecer")
    ids = query(select(Reservation.id))
    assert real in ids and len(ids) == len(DEMO_RESERVATIONS) + 1
    assert all(query(select(CafeTable.active)))


def test_examples_are_renewed_each_day(demo, query):
    with demo.app_context():
        db.session.execute(
            update(Reservation).values(created_at=Reservation.created_at - timedelta(days=2))
        )
        db.session.commit()
    before = set(query(select(Reservation.id)))
    enter(demo, "admin")
    after = set(query(select(Reservation.id)))
    assert not before & after and len(after) == len(DEMO_RESERVATIONS)
    enter(demo, "customer")
    assert set(query(select(Reservation.id))) == after


def test_demo_is_off_by_default(app, admin):
    assert app.test_client().post("/demo/admin").status_code == 404
    assert admin.post("/demo/restablecer").status_code == 404
