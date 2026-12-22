"""Comandos de terminal: `flask create-admin` y `flask seed-demo`."""

import click
from flask import Flask, current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from app.demo import seed_demo
from app.extensions import db
from app.forms import EMAIL_RULE, clean, clean_email
from app.models import Role, User
from app.passwords import MAX_LENGTH, MIN_LENGTH, hash_password


@click.command("create-admin")
@click.option("--name", prompt="Tu nombre")
@click.option("--email", prompt="Correo")
@click.password_option(prompt="Contraseña", confirmation_prompt="Repite la contraseña")
@with_appcontext
def create_admin(name: str, email: str, password: str) -> None:
    """Crea un administrador."""
    name, email = clean(name)[:80], clean_email(email)
    if not name:
        raise click.ClickException("Escribe un nombre.")
    if not EMAIL_RULE.regex.match(email):
        raise click.ClickException(EMAIL_RULE.message)
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise click.ClickException(f"Usa entre {MIN_LENGTH} y {MAX_LENGTH} caracteres.")
    if db.session.scalar(select(User).where(User.email == email)):
        raise click.ClickException(f"Ya hay una cuenta con el correo {email}.")
    db.session.add(
        User(name=name, email=email, role=Role.ADMIN.value, password_hash=hash_password(password))
    )
    db.session.commit()
    click.echo(f"Administrador creado: {email}")


@click.command("seed-demo")
@with_appcontext
def seed_demo_command() -> None:
    """Crea las cuentas y los ejemplos si DEMO_MODE=1."""
    if not current_app.config["DEMO_MODE"]:
        click.echo("DEMO_MODE está apagado: no se crearon datos de ejemplo.")
    elif seed_demo():
        click.echo("Datos de ejemplo creados.")
    else:
        click.echo("Los datos de ejemplo ya existían.")


def register(app: Flask) -> None:
    app.cli.add_command(create_admin)
    app.cli.add_command(seed_demo_command)
