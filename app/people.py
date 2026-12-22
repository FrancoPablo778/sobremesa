"""Cuentas y roles (solo administradores)."""

from flask import Blueprint, abort, flash, g, redirect, render_template, url_for
from sqlalchemy import select

from app.extensions import db
from app.forms import PersonForm
from app.models import Role, User
from app.passwords import hash_password
from app.sessions import admin_required, close_other_sessions

bp = Blueprint("people", __name__, url_prefix="/personas")


@bp.get("/")
@admin_required
def index():
    query = select(User).order_by(User.name, User.id)
    if g.user.is_demo:  # Un visitante de la demostración nunca ve correos reales.
        query = query.where(User.is_demo)
    return render_template("people.html", people=db.session.scalars(query).all())


@bp.route("/<int:person_id>/editar", methods=["GET", "POST"])
@admin_required
def edit(person_id: int):
    if g.user.is_demo:
        abort(403)
    person = db.session.get(User, person_id)
    if person is None or person.is_demo:
        abort(404)
    form = PersonForm(obj=person)
    if form.validate_on_submit():
        is_self = person.id == g.user.id
        # Nadie se quita a sí mismo el acceso, así siempre queda al menos un administrador.
        if is_self and (form.role.data != Role.ADMIN or not form.active.data):
            flash("No puedes quitarte el rol de administrador ni desactivar tu cuenta.", "error")
        else:
            person.role = form.role.data
            person.active = form.active.data
            if form.password.data:
                person.password_hash = hash_password(form.password.data)
            if form.password.data or not person.active:
                close_other_sessions(person)
            db.session.commit()
            flash(f"Cambios guardados: {person.name}.", "success")
            return redirect(url_for("people.index"))
    return render_template("person_form.html", form=form, person=person)
