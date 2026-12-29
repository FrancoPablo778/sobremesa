"""Reservaciones: la persona gestiona las suyas; el administrador, las de todos."""

from datetime import date, datetime, time, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app import schedule
from app.extensions import db
from app.forms import BookingForm, EmptyForm, SearchForm
from app.models import CafeTable, Reservation, Status, User
from app.sessions import admin_required, login_required
from app.tables import for_scene

bp = Blueprint("reservations", __name__)

MAX_UPCOMING = 3
HISTORY_SIZE = 20
TAKEN = "Alguien acaba de reservar esa mesa. Elige otra."


@bp.get("/")
@login_required
def index():
    if g.user.is_admin:
        return redirect(url_for("reservations.agenda"))
    mine = (
        select(Reservation)
        .options(joinedload(Reservation.table))
        .where(Reservation.user_id == g.user.id)
    )
    open_ones = (Reservation.status == Status.BOOKED) & (Reservation.starts_at > schedule.now())
    upcoming = db.session.scalars(mine.where(open_ones).order_by(Reservation.starts_at)).all()
    past = db.session.scalars(
        mine.where(~open_ones).order_by(Reservation.starts_at.desc()).limit(HISTORY_SIZE)
    ).all()
    return render_template("my_reservations.html", upcoming=upcoming, past=past)


@bp.get("/agenda")
@admin_required
def agenda():
    today = schedule.now().date()
    try:
        day = date.fromisoformat(request.args.get("dia", ""))
        previous, following = day - timedelta(days=1), day + timedelta(days=1)
        start, end = schedule.day_bounds(day)
    except (ValueError, OverflowError):
        day, previous, following = today, today - timedelta(days=1), today + timedelta(days=1)
        start, end = schedule.day_bounds(day)
    rows = db.session.scalars(
        select(Reservation)
        .options(joinedload(Reservation.table))
        .where(Reservation.starts_at >= start, Reservation.starts_at < end)
        .order_by(Reservation.starts_at, Reservation.id)
    ).all()
    live = [row for row in rows if row.status != Status.CANCELLED]
    tables = db.session.scalars(
        select(CafeTable)
        .where(CafeTable.active | CafeTable.id.in_([row.table_id for row in live]))
        .order_by(CafeTable.area, CafeTable.name)
    ).all()
    return render_template(
        "agenda.html",
        day=day,
        today=today,
        previous=previous,
        following=following,
        rows=rows,
        live=live,
        guests=sum(row.party_size for row in live),
        tables=tables,
        hours=schedule.HALF_HOURS[::2],
        column=schedule.column_of,
        empty=EmptyForm(),
    )


def find(reservation_id: int) -> Reservation:
    """Una reservación ajena responde 404, igual que si no existiera."""
    row = db.session.get(Reservation, reservation_id)
    if row is None or not (g.user.is_admin or row.user_id == g.user.id):
        abort(404)
    return row


def find_open(reservation_id: int) -> Reservation:
    row = find(reservation_id)
    if row.status != Status.BOOKED or row.starts_at <= schedule.now():
        abort(409)
    return row


def tables_with_state(start: datetime, people: int, ignore: int | None) -> list[dict]:
    """Todas las mesas, cada una con si cabe el grupo y si está libre a esa hora.

    Las chicas también van porque se dibujan en el local, aunque no se puedan elegir.
    """
    busy = select(Reservation.table_id).where(
        Reservation.status != Status.CANCELLED,
        Reservation.starts_at < start + schedule.STAY,
        Reservation.ends_at > start,
    )
    if ignore:
        busy = busy.where(Reservation.id != ignore)
    taken = set(db.session.scalars(busy))
    tables = db.session.scalars(
        select(CafeTable)
        .where(CafeTable.active)
        .order_by(CafeTable.area, CafeTable.seats, CafeTable.name)
    )
    return [
        {"table": table, "fits": table.seats >= people, "free": table.id not in taken}
        for table in tables
    ]


def scene_tables(options: list[dict]) -> list[dict]:
    """Lo que necesita la vista 3D de cada mesa con lugar en el plano. Sin nombres de clientes."""
    return [
        for_scene(option["table"])
        | {"state": "small" if not option["fits"] else "free" if option["free"] else "taken"}
        for option in options
        if option["table"].x is not None
    ]


def too_many_upcoming() -> bool:
    if g.user.is_admin or g.user.is_demo:
        return False
    # Bloquea la fila de la persona para que dos envíos a la vez no se salten el límite.
    db.session.execute(select(User.id).where(User.id == g.user.id).with_for_update())
    count = db.session.scalar(
        select(func.count())
        .select_from(Reservation)
        .where(
            Reservation.user_id == g.user.id,
            Reservation.status == Status.BOOKED,
            Reservation.starts_at > schedule.now(),
        )
    )
    return count >= MAX_UPCOMING


def save(row: Reservation, start: datetime, people: int, form: BookingForm) -> str | None:
    """Guarda la reservación. Devuelve el motivo si no se pudo."""
    if row.id is None and too_many_upcoming():
        db.session.rollback()
        return f"Ya tienes {MAX_UPCOMING} reservaciones próximas. Cancela una para hacer otra."
    # La mesa se bloquea para que no la quiten mientras se reserva.
    table = db.session.scalar(
        select(CafeTable)
        .where(CafeTable.id == form.mesa.data, CafeTable.active)
        .with_for_update(read=True)
    )
    if table is None or table.seats < people:
        db.session.rollback()
        return "Esa mesa no está disponible para tu grupo. Elige otra."
    row.table_id = table.id
    row.party_size = people
    row.starts_at = start
    row.ends_at = start + schedule.STAY
    row.guest_name = form.guest_name.data
    row.note = form.note.data
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        if "reservations_no_overlap" not in str(error.orig):
            raise
        return TAKEN
    return None


@bp.route("/reservar", methods=["GET", "POST"])
@login_required
def book():
    return booking_page(None)


@bp.route("/reservaciones/<int:reservation_id>/cambiar", methods=["GET", "POST"])
@login_required
def edit(reservation_id: int):
    return booking_page(find_open(reservation_id))


def booking_page(row: Reservation | None):
    row_id = row.id if row else None
    start = row.starts_at.astimezone(schedule.TIMEZONE) if row else schedule.next_start()
    defaults = {
        "fecha": start.date(),
        "hora": f"{start:%H:%M}",
        "personas": row.party_size if row else 2,
    }
    # Con filtros en la dirección se usan esos; sin ellos, los valores de partida.
    search = SearchForm(request.args or None, data=defaults)
    if request.args:
        valid = search.validate()
    else:
        search = SearchForm(formdata=None, data=defaults)
        valid = True
    form = BookingForm(
        data={
            "mesa": row.table_id if row else None,
            "guest_name": row.guest_name if row else ("" if g.user.is_admin else g.user.name),
            "note": row.note if row else "",
        }
    )
    options = []
    if valid:
        hour = time.fromisoformat(search.hora.data)
        problem = schedule.problem_with(search.fecha.data, hour)
        if problem:
            search.fecha.errors = [problem]
            valid = False
    if valid:
        start = schedule.at(search.fecha.data, hour)
        people = search.personas.data
        if form.validate_on_submit():
            is_new = row is None
            target = row or Reservation(user_id=g.user.id)
            problem = save(target, start, people, form)
            if problem is None:
                flash("Mesa reservada." if is_new else "Reservación cambiada.", "success")
                if g.user.is_admin:
                    return redirect(url_for("reservations.agenda", dia=search.fecha.data))
                return redirect(url_for("reservations.index"))
            form.mesa.errors = [problem]
        options = tables_with_state(start, people, row_id)
    today = schedule.now().date()
    return render_template(
        "booking.html",
        search=search,
        form=form,
        options=[option for option in options if option["fits"]],
        scene=scene_tables(options),
        valid=valid,
        editing=row_id is not None,
        first_day=today,
        last_day=today + timedelta(days=schedule.MAX_DAYS_AHEAD),
        stay=int(schedule.STAY.total_seconds() // 60),
    )


@bp.route("/reservaciones/<int:reservation_id>/cancelar", methods=["GET", "POST"])
@login_required
def cancel(reservation_id: int):
    row = find_open(reservation_id)
    form = EmptyForm()
    if form.validate_on_submit():
        row.status = Status.CANCELLED.value
        day = row.starts_at.astimezone(schedule.TIMEZONE).date()
        db.session.commit()
        flash("Reservación cancelada. La mesa quedó libre.", "success")
        if g.user.is_admin:
            return redirect(url_for("reservations.agenda", dia=day))
        return redirect(url_for("reservations.index"))
    return render_template("reservation_cancel.html", row=row, form=form)


@bp.post("/reservaciones/<int:reservation_id>/llego")
@admin_required
def arrived(reservation_id: int):
    row = find(reservation_id)
    if row.status != Status.BOOKED:
        abort(409)
    row.status = Status.ARRIVED.value
    day = row.starts_at.astimezone(schedule.TIMEZONE).date()
    name = row.guest_name
    db.session.commit()
    flash(f"{name} ya llegó.", "success")
    return redirect(url_for("reservations.agenda", dia=day))
