"""Mesas de la cafetería (solo administradores)."""

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import schedule
from app.extensions import db
from app.forms import EmptyForm, TableForm
from app.models import CafeTable, Reservation, Status
from app.sessions import admin_required

bp = Blueprint("tables", __name__, url_prefix="/mesas")

REPEATED = "Ya hay una mesa con ese nombre. Revisa también las que quitaste."


def areas() -> list[str]:
    return list(db.session.scalars(select(CafeTable.area).distinct().order_by(CafeTable.area)))


def largest_upcoming_party(table_id: int) -> int:
    """El grupo más grande que tiene reservada la mesa a futuro; 0 si no hay ninguno."""
    return db.session.scalar(
        select(func.coalesce(func.max(Reservation.party_size), 0)).where(
            Reservation.table_id == table_id,
            Reservation.status == Status.BOOKED,
            Reservation.starts_at > schedule.now(),
        )
    )


def find(table_id: int, lock: bool = False) -> CafeTable:
    query = select(CafeTable).where(CafeTable.id == table_id)
    return db.session.scalar(query.with_for_update() if lock else query) or abort(404)


def save_or_explain(form: TableForm) -> bool:
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        form.name.errors = [REPEATED]
        return False
    return True


@bp.get("/")
@admin_required
def index():
    tables = db.session.scalars(
        select(CafeTable).order_by(CafeTable.active.desc(), CafeTable.area, CafeTable.name)
    ).all()
    return render_template("tables.html", tables=tables, empty=EmptyForm())


@bp.route("/nueva", methods=["GET", "POST"])
@admin_required
def create():
    form = TableForm()
    if form.validate_on_submit():
        table = CafeTable()
        form.populate_obj(table)
        db.session.add(table)
        if save_or_explain(form):
            flash(f"Mesa creada: {form.name.data}.", "success")
            return redirect(url_for("tables.index"))
    return render_template("table_form.html", form=form, table=None, areas=areas())


@bp.route("/<int:table_id>/editar", methods=["GET", "POST"])
@admin_required
def edit(table_id: int):
    form = TableForm()
    valid = form.validate_on_submit()
    table = find(table_id, lock=valid)
    if valid:
        largest = largest_upcoming_party(table_id)
        if form.seats.data < largest:
            form.seats.errors = [f"Hay una reservación próxima para {largest} personas."]
        else:
            form.populate_obj(table)
            if save_or_explain(form):
                flash(f"Cambios guardados: {form.name.data}.", "success")
                return redirect(url_for("tables.index"))
            table = find(table_id)
    elif not form.is_submitted():
        form = TableForm(obj=table)
    return render_template("table_form.html", form=form, table=table, areas=areas())


@bp.post("/<int:table_id>/quitar")
@admin_required
def remove(table_id: int):
    table = find(table_id, lock=True)
    if largest_upcoming_party(table_id):
        flash(f"{table.name} tiene reservaciones próximas. Cámbialas de mesa antes.", "error")
    else:
        table.active = False
        db.session.commit()
        flash(f"Mesa quitada: {table.name}.", "success")
    return redirect(url_for("tables.index"))


@bp.post("/<int:table_id>/recuperar")
@admin_required
def restore(table_id: int):
    table = find(table_id)
    table.active = True
    db.session.commit()
    flash(f"Mesa recuperada: {table.name}.", "success")
    return redirect(url_for("tables.index"))
