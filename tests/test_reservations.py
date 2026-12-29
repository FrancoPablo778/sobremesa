import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import schedule
from app.models import Reservation, Status
from tests.conftest import booking_url, tomorrow


def book(client, start=None, people=2, table=1, **extra):
    data = {"mesa": table, "guest_name": "Ana", "note": ""} | extra
    return client.post(booking_url(start, people), data=data)


def test_booking_saves_everything(ana, make_table, query):
    make_table()
    assert book(ana, note="Ventana").status_code == 302
    row = query(select(Reservation))[0]
    assert row.starts_at == tomorrow() and row.ends_at - row.starts_at == schedule.STAY
    assert (row.party_size, row.note, row.status) == (2, "Ventana", Status.BOOKED)
    assert "Mesa 1" in ana.get("/").text


@pytest.mark.parametrize(
    "minutes,ok", [(-90, True), (-60, False), (0, False), (60, False), (90, True)]
)
def test_overlaps_are_rejected_but_back_to_back_is_fine(ana, make_table, query, minutes, ok):
    make_table()
    book(ana, tomorrow(12))
    response = book(ana, tomorrow(12) + timedelta(minutes=minutes))
    assert (response.status_code == 302) == ok
    assert len(query(select(Reservation))) == 1 + ok


def test_cancelled_booking_frees_the_table(ana, make_table, query):
    make_table()
    book(ana)
    assert ana.get("/reservaciones/1/cancelar").status_code == 200
    ana.post("/reservaciones/1/cancelar")
    assert book(ana).status_code == 302
    assert ana.post("/reservaciones/1/cancelar").status_code == 409
    assert sorted(query(select(Reservation.status))) == ["booked", "cancelled"]


def test_simultaneous_bookings_leave_one_winner(make_user, login, make_table, query):
    make_table()
    clients = []
    for number in range(8):
        make_user(f"p{number}")
        clients.append(login(f"p{number}"))
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda client: book(client).status_code, clients))
    assert sorted(codes) == [200] * 7 + [302]
    assert len(query(select(Reservation))) == 1


def test_limit_of_upcoming_bookings(ana, make_table):
    make_table()
    codes = [book(ana, tomorrow(hour)).status_code for hour in (8, 10, 12)]
    assert codes == [302] * 3
    assert "Cancela una" in book(ana, tomorrow(14)).text


@pytest.mark.parametrize(
    "start",
    [tomorrow() - timedelta(days=2), tomorrow() + timedelta(days=40), tomorrow(7), tomorrow(20)],
)
def test_times_outside_the_rules_are_rejected(ana, make_table, query, start):
    make_table()
    assert "field-error" in book(ana, start).text
    assert query(select(Reservation)) == []


@pytest.mark.parametrize("people,table", [(5, 1), (2, 99), (2, 2), (2, ""), (0, 1), (13, 1)])
def test_unsuitable_tables_are_rejected(ana, make_table, query, people, table):
    make_table()
    make_table("Quitada", active=False)
    assert "Mesa reservada" not in book(ana, people=people, table=table).text
    assert query(select(Reservation)) == []


def test_edit_moves_the_same_booking(ana, make_table, query):
    make_table()
    make_table("Mesa 2")
    book(ana)
    page = ana.get("/reservaciones/1/cambiar")
    assert "checked" in page.text  # su propia mesa sigue disponible para ella
    url = booking_url(tomorrow(10, 30), 3, "/reservaciones/1/cambiar")
    assert ana.post(url, data={"mesa": 1, "guest_name": "Ana"}).status_code == 302
    rows = query(select(Reservation))
    assert len(rows) == 1 and (rows[0].starts_at, rows[0].party_size) == (tomorrow(10, 30), 3)


def test_edit_into_a_taken_table_keeps_the_original(
    ana, make_user, make_table, make_reservation, query
):
    make_table()
    make_table("Mesa 2")
    make_reservation(make_user("otra"), 2)
    book(ana)
    url = booking_url(path="/reservaciones/2/cambiar")
    assert "acaba de reservar" in ana.post(url, data={"mesa": 2, "guest_name": "Ana"}).text
    assert query(select(Reservation.table_id).where(Reservation.id == 2)) == [1]


def test_past_bookings_cannot_change(make_user, login, make_table, make_reservation):
    make_table()
    make_reservation(make_user("ana"), start=tomorrow() - timedelta(days=3))
    ana = login("ana")
    assert ana.get("/reservaciones/1/cambiar").status_code == 409
    assert "Terminada" in ana.get("/").text


def test_agenda_and_arrival(admin, make_table, query):
    make_table()
    book(admin, guest_name="<b>Lucía</b>")
    page = admin.get(f"/agenda?dia={tomorrow():%Y-%m-%d}").text
    assert "&lt;b&gt;Lucía" in page and "1 reservación, 2 personas" in page
    admin.post("/reservaciones/1/llego")
    assert query(select(Reservation.status)) == [Status.ARRIVED]
    assert admin.post("/reservaciones/1/llego").status_code == 409


@pytest.mark.parametrize("day", ["", "x", "0001-01-01", "9999-12-31", "2026-02-30"])
def test_odd_days_do_not_break_the_agenda(admin, day):
    assert admin.get(f"/agenda?dia={day}").status_code == 200


@pytest.mark.parametrize(
    "args", ["fecha=x", "fecha=9999-12-31&hora=10:00&personas=2", "hora=25:00"]
)
def test_odd_searches_do_not_break(ana, args):
    assert ana.get(f"/reservar?{args}").status_code == 200


def test_unknown_ids_are_404(ana):
    assert ana.get("/reservaciones/99999999999999999999999/cambiar").status_code == 404


def test_schedule_columns():
    assert schedule.column_of(tomorrow(8)) == 0
    assert schedule.column_of(tomorrow(10, 30)) == 5
    assert schedule.column_of(tomorrow(23)) == len(schedule.HALF_HOURS) - 3


def test_scene_shows_the_real_state_of_each_table(ana, make_user, make_table, make_reservation):
    other = make_user("beto")
    make_table("Mesa 1", x=1.0, y=1.0)
    make_table("Mesa 2", x=3.0, y=1.0)
    make_table("Barra 1", seats=1, x=5.0, y=1.0)
    make_table("Sin lugar")
    make_reservation(other, 2, guest_name="Beto Secreto")
    page = ana.get(booking_url()).text
    tables = json.loads(re.search(r"data-tables='(.*?)'", page)[1])
    states = {table["name"]: table["state"] for table in tables}
    assert states == {"Mesa 1": "free", "Mesa 2": "taken", "Barra 1": "small"}
    assert "Sin lugar" in page  # Sigue en la lista, aunque no esté en el plano.
    assert "Beto" not in page


def test_booking_works_without_a_floor_plan(ana, make_table):
    make_table()
    page = ana.get(booking_url()).text
    assert 'id="local"' not in page and 'name="mesa"' in page


def test_table_names_cannot_break_out_of_the_scene_data(ana, make_table):
    make_table("""'"><script>x</script>""", x=1.0, y=1.0)
    page = ana.get(booking_url()).text
    assert "<script>x" not in page
    assert page.count("data-tables='") == 1 and "'\"><" not in page
