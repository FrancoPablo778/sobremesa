"""Crear cuenta, entrar, salir y administrar la cuenta propia."""

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import passwords, throttle
from app.extensions import db
from app.forms import ChangePasswordForm, EmptyForm, LoginForm, SignupForm
from app.models import LoginSession, Role, User
from app.sessions import close_other_sessions, close_session, login_required, open_session

bp = Blueprint("auth", __name__)


def safe_next(target: str | None) -> str:
    """Solo acepta rutas de este sitio, para que nadie arme un enlace que saque a otro."""
    if (
        target
        and target.startswith("/")
        and not target.startswith("//")
        and "\\" not in target
        and target.isprintable()
    ):
        return target
    return url_for("reservations.index")


@bp.route("/entrar", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("reservations.index"))
    form = LoginForm()
    status = 200
    if form.validate_on_submit():
        email = form.email.data
        if seconds := throttle.seconds_left(email):
            flash(f"Demasiados intentos. Vuelve a probar en {seconds} segundos.", "error")
            status = 429
        else:
            person = db.session.scalar(select(User).where(User.email == email))
            valid = passwords.matches(form.password.data, person and person.password_hash)
            if valid and person.active:
                throttle.clear(email)
                open_session(person)
                return redirect(safe_next(request.args.get("next")))
            throttle.record_failure(email)
            flash("El correo o la contraseña no son correctos.", "error")
            status = 401
    return render_template("login.html", form=form), status


@bp.route("/crear-cuenta", methods=["GET", "POST"])
def signup():
    if g.user:
        return redirect(url_for("reservations.index"))
    # En la demostración pública no se piden datos reales: los vería cualquier visitante.
    if current_app.config["DEMO_MODE"]:
        abort(404)
    form = SignupForm()
    if form.validate_on_submit():
        person = User(
            name=form.name.data,
            email=form.email.data,
            password_hash=passwords.hash_password(form.password.data),
            role=Role.CUSTOMER.value,
        )
        db.session.add(person)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            form.email.errors = ["Ya hay una cuenta con este correo. Prueba a entrar."]
        else:
            open_session(person)
            flash("Cuenta creada. Ya puedes reservar tu mesa.", "success")
            return redirect(url_for("reservations.book"))
    return render_template("signup.html", form=form)


@bp.post("/salir")
@login_required
def logout():
    close_session()
    flash("Cerraste sesión.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/mi-cuenta", methods=["GET", "POST"])
@login_required
def account():
    # Las cuentas de demostración las comparten todos los visitantes.
    if g.user.is_demo:
        if request.method == "POST":
            abort(403)
        return render_template("account.html", form=None)
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not passwords.matches(form.current.data, g.user.password_hash):
            form.current.errors = ["Esta no es tu contraseña actual."]
        else:
            g.user.password_hash = passwords.hash_password(form.new.data)
            close_other_sessions(g.user)
            db.session.commit()
            flash("Contraseña cambiada. Se cerraron tus otras sesiones.", "success")
            return redirect(url_for("auth.account"))
    devices = db.session.scalars(
        select(LoginSession)
        .where(LoginSession.user_id == g.user.id)
        .order_by(LoginSession.created_at.desc())
    ).all()
    return render_template("account.html", form=form, devices=devices, empty=EmptyForm())


@bp.post("/mi-cuenta/cerrar-otras")
@login_required
def close_others():
    if g.user.is_demo:
        abort(403)
    close_other_sessions(g.user)
    db.session.commit()
    flash("Se cerraron tus otras sesiones.", "success")
    return redirect(url_for("auth.account"))
