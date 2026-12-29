"""Demostración con datos ficticios. Todo aquí exige DEMO_MODE=1.

Solo borra reservaciones hechas por las cuentas de demostración, nunca las de personas reales.
"""

import secrets
from datetime import time, timedelta

from flask import Blueprint, abort, current_app, flash, redirect, url_for
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app import schedule
from app.extensions import db
from app.models import CafeTable, Reservation, Role, Status, User
from app.passwords import hash_password
from app.sessions import admin_required, open_session

bp = Blueprint("demo", __name__)

DEMO_USERS = {
    Role.ADMIN: ("admin@demo.example", "Administrador de prueba"),
    Role.CUSTOMER: ("cliente@demo.example", "Cliente de prueba"),
}
# Mesa, zona, lugares y su centro en el plano (ver `floor.py`).
DEMO_TABLES = [
    ("Barra 1", "Barra", 1, 0.72, 1.0),
    ("Barra 2", "Barra", 1, 0.72, 2.5),
    ("Barra 3", "Barra", 1, 0.72, 4.0),
    ("Mesa 1", "Salón", 2, 2.25, 1.2),
    ("Mesa 2", "Salón", 2, 2.25, 3.6),
    ("Mesa 3", "Salón", 4, 5.9, 1.2),
    ("Mesa 4", "Salón", 4, 5.9, 3.5),
    ("Mesa 5", "Salón", 6, 6.1, 6.25),
    ("Jardín 1", "Terraza", 2, 0.75, -1.85),
    ("Jardín 2", "Terraza", 4, 2.2, -1.85),
    ("Jardín 3", "Terraza", 8, 5.75, -1.85),
]
# Días desde hoy, hora, mesa, personas, a nombre de, nota, de quién es.
DEMO_RESERVATIONS = [
    (0, time(8, 30), "Mesa 1", 2, "Lucía", "", Role.ADMIN),
    (
        0,
        time(9, 0),
        "Barra 2",
        1,
        "Tomás",
        "Trae computadora",
        Role.ADMIN,
    ),
    (
        0,
        time(10, 0),
        "Jardín 2",
        4,
        "Renata",
        "Una persona con alergia a la nuez",
        Role.ADMIN,
    ),
    (0, time(11, 30), "Mesa 3", 3, "Iván", "", Role.ADMIN),
    (0, time(13, 0), "Mesa 1", 2, "Sofía", "", Role.ADMIN),
    (
        0,
        time(16, 0),
        "Jardín 3",
        7,
        "Club de lectura",
        "Pidieron cuentas separadas",
        Role.ADMIN,
    ),
    (0, time(17, 30), "Mesa 5", 5, "Familia Ríos", "Una silla para bebé", Role.ADMIN),
    (0, time(18, 0), "Mesa 2", 2, "Óscar", "", Role.ADMIN),
    (1, time(9, 30), "Mesa 4", 4, "Valeria", "", Role.ADMIN),
    (1, time(17, 0), "Jardín 1", 2, "Cliente de prueba", "Es un cumpleaños", Role.CUSTOMER),
    (1, time(17, 30), "Jardín 3", 8, "Equipo de diseño", "", Role.ADMIN),
    (4, time(10, 30), "Mesa 3", 3, "Cliente de prueba", "", Role.CUSTOMER),
]


def demo_users() -> dict[str, User]:
    return {user.role: user for user in db.session.scalars(select(User).where(User.is_demo))}


def seed_demo() -> bool:
    """Crea las cuentas y los ejemplos la primera vez. Repetirlo no hace nada."""
    if demo_users():
        return False
    for role, (email, name) in DEMO_USERS.items():
        db.session.add(
            User(
                email=email,
                name=name,
                role=role.value,
                is_demo=True,
                # Contraseña al azar que nadie conoce: a estas cuentas se entra con el botón.
                password_hash=hash_password(secrets.token_urlsafe(32)),
            )
        )
    db.session.commit()
    refill()
    return True


def refill() -> None:
    """Deja mesas y reservaciones de ejemplo como al principio, con fechas a partir de hoy."""
    # Un solo relleno a la vez, aunque entren varios visitantes juntos.
    db.session.execute(select(func.pg_advisory_xact_lock(7263)))
    users = demo_users()
    ids = [user.id for user in users.values()]
    db.session.execute(delete(Reservation).where(Reservation.user_id.in_(ids)))

    db.session.execute(update(CafeTable).values(active=False))
    tables = {table.name: table for table in db.session.scalars(select(CafeTable))}
    for name, area, seats, x, y in DEMO_TABLES:
        table = tables.setdefault(name, CafeTable(name=name))
        table.area, table.seats, table.active = area, seats, True
        table.x, table.y, table.turned = x, y, False
        db.session.add(table)
    db.session.flush()

    today = schedule.now().date()
    for days, hour, table, people, guest, note, role in DEMO_RESERVATIONS:
        start = schedule.at(today + timedelta(days=days), hour)
        try:
            with db.session.begin_nested():  # Si choca con una reservación real, se omite.
                db.session.add(
                    Reservation(
                        table_id=tables[table].id,
                        user_id=users[role].id,
                        guest_name=guest,
                        party_size=people,
                        starts_at=start,
                        ends_at=start + schedule.STAY,
                        note=note,
                        status=Status.BOOKED.value,
                    )
                )
        except IntegrityError:
            pass
    db.session.commit()


def is_stale() -> bool:
    """Los ejemplos se renuevan cada día; si no, la agenda de hoy aparecería vacía."""
    newest = db.session.scalar(
        select(func.max(Reservation.created_at)).join(User).where(User.is_demo)
    )
    today = schedule.now().date()
    return newest is None or newest.astimezone(schedule.TIMEZONE).date() < today


@bp.before_request
def only_in_demo():
    if not current_app.config["DEMO_MODE"]:
        abort(404)


@bp.post("/demo/<role>")
def enter(role: str):
    """Entrada con un clic."""
    person = demo_users().get(role)
    if person is None:
        abort(404)
    if is_stale():
        refill()
    open_session(person)
    return redirect(url_for("reservations.index"))


@bp.post("/demo/restablecer")
@admin_required
def reset():
    refill()
    flash("Los datos de ejemplo están como al principio.", "success")
    return redirect(url_for("reservations.agenda"))
