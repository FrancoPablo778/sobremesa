"""Sobremesa: reservaciones de mesas para cafeterías, con cuentas y roles."""

from flask import Flask, render_template
from flask_wtf.csrf import CSRFError
from sqlalchemy.exc import DataError
from werkzeug.middleware.proxy_fix import ProxyFix

from app import auth, cli, demo, people, reservations, schedule, sessions, tables
from app.config import load_config
from app.extensions import csrf, db, migrate

ERRORS = {
    400: ("No se pudo procesar", "Vuelve atrás, recarga la página e inténtalo de nuevo."),
    403: ("No tienes permiso", "Tu cuenta no puede hacer esto. Pídeselo a un administrador."),
    404: ("Esta página no existe", "Revisa la dirección o vuelve a tus reservaciones."),
    409: ("Ya no se puede cambiar", "Esta reservación ya pasó, se canceló o la persona ya llegó."),
    500: ("Algo falló en el servidor", "Espera un momento e inténtalo de nuevo."),
}


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(load_config())
    app.config.update(overrides or {})
    # Render recibe el HTTPS y reenvía la petición; esto recupera el esquema original.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1)

    db.init_app(app)
    migrate.init_app(app, db)
    # Primero la sesión y luego CSRF: si el token falla, la página de error ya sabe quién es.
    sessions.init_app(app)
    csrf.init_app(app)
    for module in (auth, reservations, tables, people, demo):
        app.register_blueprint(module.bp)
    cli.register(app)

    @app.get("/health")
    def health():
        # No consulta la base a propósito: así las revisiones de Render la dejan dormir.
        return {"status": "ok"}

    register_errors(app)
    app.jinja_env.globals["now"] = schedule.now
    app.add_template_filter(schedule.long_date, "long_date")
    app.add_template_filter(lambda moment: moment.astimezone(schedule.TIMEZONE), "local")

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; form-action 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if response.mimetype == "text/html":
            # Que el botón "atrás" no muestre datos después de salir.
            response.headers["Cache-Control"] = "no-store"
        return response

    return app


def register_errors(app: Flask) -> None:
    def show(code: int):
        title, advice = ERRORS[code]
        return render_template("error.html", title=title, advice=advice), code

    for code in (403, 404, 409):
        app.register_error_handler(code, lambda _error, code=code: show(code))
    app.register_error_handler(CSRFError, lambda _error: show(400))

    @app.errorhandler(DataError)
    def invalid_data(_error):
        db.session.rollback()  # Por ejemplo, un id más grande de lo que cabe en la columna.
        return show(404)

    @app.errorhandler(500)
    def server_error(_error):
        # Página sin menú: si la base falló, consultar la cuenta volvería a fallar.
        title, advice = ERRORS[500]
        return render_template("error_500.html", title=title, advice=advice), 500
