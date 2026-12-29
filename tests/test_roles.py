"""Matriz de permisos: qué responde el servidor a cada quien, sin depender de los botones."""

import pytest
from sqlalchemy import select

from app.models import CafeTable, Reservation, Role, Status, User

ADMIN_ONLY = [
    ("GET", "/agenda"),
    ("POST", "/reservaciones/1/llego"),
    ("GET", "/mesas/"),
    ("GET", "/mesas/nueva"),
    ("POST", "/mesas/nueva"),
    ("GET", "/mesas/1/editar"),
    ("POST", "/mesas/1/editar"),
    ("POST", "/mesas/1/quitar"),
    ("POST", "/mesas/1/recuperar"),
    ("GET", "/mesas/acomodo"),
    ("POST", "/mesas/acomodo"),
    ("GET", "/personas/"),
    ("GET", "/personas/1/editar"),
    ("POST", "/personas/1/editar"),
]
OWNER_ONLY = [
    ("GET", "/reservaciones/1/cambiar"),
    ("POST", "/reservaciones/1/cambiar"),
    ("GET", "/reservaciones/1/cancelar"),
    ("POST", "/reservaciones/1/cancelar"),
]
SIGNED_IN = [("GET", "/"), ("GET", "/reservar"), ("GET", "/mi-cuenta")]


@pytest.fixture
def someone_elses(make_user, make_table, make_reservation):
    return make_reservation(make_user("otra"), make_table())


@pytest.mark.parametrize("method,path", ADMIN_ONLY)
def test_customer_is_forbidden_from_admin_pages(someone_elses, ana, method, path):
    assert ana.open(path, method=method).status_code == 403


@pytest.mark.parametrize("method,path", OWNER_ONLY)
def test_customer_cannot_touch_someone_elses(someone_elses, ana, query, method, path):
    assert ana.open(path, method=method).status_code == 404
    assert query(select(Reservation.status)) == [Status.BOOKED]


@pytest.mark.parametrize("method,path", ADMIN_ONLY + OWNER_ONLY + SIGNED_IN)
def test_visitor_is_sent_to_login(app, someone_elses, method, path):
    response = app.test_client().open(path, method=method)
    assert response.status_code == 302 and "/entrar" in response.location


@pytest.mark.parametrize("method,path", SIGNED_IN)
def test_customer_opens_common_pages(ana, method, path):
    assert ana.open(path, method=method).status_code == 200


def test_admin_opens_someone_elses(someone_elses, admin):
    for method, path in OWNER_ONLY[:3]:
        assert admin.open(path, method=method).status_code == 200


def test_promotion_and_deactivation_apply_at_once(make_user, login, admin):
    ana_id = make_user("ana")
    ana = login("ana")
    admin.post(f"/personas/{ana_id}/editar", data={"role": "admin", "active": "y"})
    assert ana.get("/agenda").status_code == 200
    admin.post(f"/personas/{ana_id}/editar", data={"role": "customer"})
    assert ana.get("/").status_code == 302


def test_new_password_set_by_admin_works(make_user, login, admin):
    ana_id = make_user("ana")
    old = login("ana")
    data = {"role": "customer", "active": "y", "password": "clave-nueva-123"}
    admin.post(f"/personas/{ana_id}/editar", data=data)
    assert old.get("/").status_code == 302
    login("ana", "clave-nueva-123")


def test_admin_cannot_remove_own_access(admin, query):
    for data in ({"role": "customer", "active": "y"}, {"role": "admin"}):
        assert "No puedes quitarte" in admin.post("/personas/1/editar", data=data).text
    person = query(select(User))[0]
    assert person.role == Role.ADMIN and person.active


def test_tables_crud(admin, query):
    data = {"name": "Mesa 9", "area": "Salón", "seats": "4"}
    admin.post("/mesas/nueva", data=data)
    assert "Ya hay una mesa" in admin.post("/mesas/nueva", data=data).text
    assert "field-error" in admin.post("/mesas/nueva", data=data | {"seats": "13"}).text
    admin.post("/mesas/1/editar", data=data | {"seats": "6"})
    admin.post("/mesas/1/quitar")
    table = query(select(CafeTable))[0]
    assert (table.seats, table.active) == (6, False)
    assert "Mesas quitadas" in admin.get("/mesas/").text
    admin.post("/mesas/1/recuperar")
    assert query(select(CafeTable.active)) == [True]


def test_table_with_bookings_cannot_be_removed_or_shrunk(someone_elses, admin, query):
    admin.post("/mesas/1/quitar")
    data = {"name": "Mesa 1", "area": "Salón", "seats": "1"}
    assert "reservación próxima para 2" in admin.post("/mesas/1/editar", data=data).text
    table = query(select(CafeTable))[0]
    assert (table.seats, table.active) == (4, True)


def test_layout_saves_moves_and_removes_spots(admin, make_table, query):
    make_table("Mesa 1", x=1.0, y=1.0)
    make_table("Mesa 2", x=2.0, y=3.0, turned=True)
    make_table("Mesa 3", x=5.0, y=5.0)
    data = {"x-1": "2,5", "y-1": "-1.856", "giro-1": "on", "x-2": "", "y-2": ""}
    assert admin.post("/mesas/acomodo", data=data).status_code == 302
    one, two, three = query(select(CafeTable).order_by(CafeTable.id))
    assert (one.x, one.y, one.turned) == (2.5, -1.86, True)
    assert (two.x, two.y, two.turned) == (None, None, False)
    assert (three.x, three.y) == (5.0, 5.0)  # No venía en el formulario: no se toca.


@pytest.mark.parametrize("x, y", [("99", "1"), ("1", "-9"), ("nan", "1"), ("inf", "1"), ("1", "")])
def test_layout_rejects_bad_spots_without_saving_the_rest(admin, make_table, query, x, y):
    make_table("Mesa 1", x=1.0, y=1.0)
    make_table("Mesa 2", x=2.0, y=3.0)
    page = admin.post("/mesas/acomodo", data={"x-1": "4", "y-1": "4", "x-2": x, "y-2": y})
    assert "Revisa las medidas de: Mesa 2." in page.text
    assert [t.x for t in query(select(CafeTable).order_by(CafeTable.id))] == [1.0, 2.0]
