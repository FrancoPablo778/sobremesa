"""Formularios y validación de lo que escribe la persona."""

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
)
from wtforms.validators import (
    DataRequired,
    EqualTo,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
)

from app.models import MAX_SEATS, ROLE_LABELS
from app.passwords import MAX_LENGTH, MIN_LENGTH
from app.schedule import START_TIMES


def clean(value: str | None) -> str:
    # PostgreSQL no admite el carácter nulo dentro de un texto.
    return (value or "").replace("\x00", "").strip()


def clean_email(value: str | None) -> str:
    return clean(value).lower()


REQUIRED = DataRequired("Este dato es obligatorio.")
EMAIL_RULE = Regexp(
    r"^[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+\Z", message="Escribe un correo como nombre@ejemplo.com."
)
PASSWORD_RULE = Length(MIN_LENGTH, MAX_LENGTH, f"Usa entre {MIN_LENGTH} y {MAX_LENGTH} caracteres.")


class Form(FlaskForm):
    class Meta(FlaskForm.Meta):
        locales = ["es"]


class EmptyForm(Form):
    """Solo lleva el token CSRF; para botones que envían una acción sin datos."""


class LoginForm(Form):
    email = StringField("Correo", filters=[clean_email], validators=[REQUIRED, Length(max=254)])
    password = PasswordField("Contraseña", validators=[REQUIRED, Length(max=MAX_LENGTH)])


class SignupForm(Form):
    name = StringField("Nombre", filters=[clean], validators=[REQUIRED, Length(max=80)])
    email = StringField(
        "Correo", filters=[clean_email], validators=[REQUIRED, Length(max=254), EMAIL_RULE]
    )
    password = PasswordField("Contraseña", validators=[REQUIRED, PASSWORD_RULE])


class ChangePasswordForm(Form):
    current = PasswordField("Contraseña actual", validators=[REQUIRED, Length(max=MAX_LENGTH)])
    new = PasswordField("Contraseña nueva", validators=[REQUIRED, PASSWORD_RULE])
    repeat = PasswordField(
        "Repite la contraseña nueva",
        validators=[REQUIRED, EqualTo("new", "Las contraseñas no coinciden.")],
    )


class SearchForm(Form):
    """Cuándo y cuántos. Viaja en la dirección (GET), así que no lleva token CSRF."""

    class Meta(Form.Meta):
        csrf = False

    fecha = DateField("Día", validators=[InputRequired("Elige un día.")])
    hora = SelectField("Hora", choices=[(f"{t:%H:%M}", f"{t:%H:%M}") for t in START_TIMES])
    personas = IntegerField(
        "Personas",
        validators=[
            InputRequired("Escribe cuántas personas."),
            NumberRange(1, MAX_SEATS, f"Escribe un número entre 1 y {MAX_SEATS}."),
        ],
    )


class BookingForm(Form):
    mesa = IntegerField("Mesa", validators=[InputRequired("Elige una mesa.")])
    guest_name = StringField("A nombre de", filters=[clean], validators=[REQUIRED, Length(max=80)])
    note = StringField("Nota (opcional)", filters=[clean], validators=[Optional(), Length(max=200)])


class TableForm(Form):
    name = StringField("Nombre", filters=[clean], validators=[REQUIRED, Length(max=40)])
    area = StringField("Zona", filters=[clean], validators=[REQUIRED, Length(max=40)])
    seats = IntegerField(
        "Lugares",
        validators=[
            InputRequired("Escribe cuántos lugares tiene."),
            NumberRange(1, MAX_SEATS, f"Escribe un número entre 1 y {MAX_SEATS}."),
        ],
    )


class PersonForm(Form):
    role = SelectField(
        "Rol", choices=[(role.value, label) for role, label in ROLE_LABELS.items()][::-1]
    )
    active = BooleanField("Puede entrar a su cuenta")
    password = PasswordField("Nueva contraseña", validators=[Optional(), PASSWORD_RULE])
