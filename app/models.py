"""Tablas de la base: personas, sesiones, freno de intentos, mesas y reservaciones."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import floor
from app.extensions import db

MAX_SEATS = 12


class Role(StrEnum):
    ADMIN = "admin"
    CUSTOMER = "customer"


class Status(StrEnum):
    BOOKED = "booked"
    ARRIVED = "arrived"
    CANCELLED = "cancelled"


ROLE_LABELS = {Role.ADMIN: "Administrador", Role.CUSTOMER: "Cliente"}
STATUS_LABELS = {
    Status.BOOKED: "Reservada",
    Status.ARRIVED: "Ya llegó",
    Status.CANCELLED: "Cancelada",
}


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'customer')", name="role_valid"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=Role.CUSTOMER.value)
    active: Mapped[bool] = mapped_column(server_default="true", default=True)
    is_demo: Mapped[bool] = mapped_column(server_default="false", default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def role_label(self) -> str:
        return ROLE_LABELS[Role(self.role)]


class LoginSession(db.Model):
    """Una fila por dispositivo con la sesión abierta. Borrarla cierra esa sesión."""

    __tablename__ = "login_sessions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # Se guarda el hash del código, no el código: quien lea la base no puede suplantar a nadie.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    device: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class LoginThrottle(db.Model):
    """Fallos seguidos por correo, para ir alargando la espera entre intentos."""

    __tablename__ = "login_throttles"

    email: Mapped[str] = mapped_column(String(254), primary_key=True)
    failures: Mapped[int]
    last_failure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CafeTable(db.Model):
    __tablename__ = "cafe_tables"
    __table_args__ = (
        CheckConstraint(f"seats BETWEEN 1 AND {MAX_SEATS}", name="seats_valid"),
        CheckConstraint(
            f"(x IS NULL AND y IS NULL) OR (x IS NOT NULL AND y IS NOT NULL "
            f"AND x BETWEEN 0 AND {floor.WIDTH} AND y BETWEEN {floor.FRONT} AND {floor.BACK})",
            name="spot_valid",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    area: Mapped[str] = mapped_column(String(40))
    seats: Mapped[int]
    # Quitar una mesa solo la oculta, para conservar las reservaciones que tuvo.
    active: Mapped[bool] = mapped_column(server_default="true", default=True)
    # Centro de la mesa en el plano, en metros (ver `floor.py`). Sin lugar, solo sale en la lista.
    x: Mapped[float | None]
    y: Mapped[float | None]
    turned: Mapped[bool] = mapped_column(server_default="false", default=False)


class Reservation(db.Model):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("status IN ('booked', 'arrived', 'cancelled')", name="status_valid"),
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        CheckConstraint("party_size > 0", name="party_size_positive"),
        # PostgreSQL mismo impide dos reservaciones que se encimen en una mesa, aunque dos
        # personas pulsen "Reservar" en el mismo instante.
        ExcludeConstraint(
            ("table_id", "="),
            (text("tstzrange(starts_at, ends_at)"), "&&"),
            where=text("status <> 'cancelled'"),
            using="gist",
            name="reservations_no_overlap",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    table_id: Mapped[int] = mapped_column(ForeignKey("cafe_tables.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    guest_name: Mapped[str] = mapped_column(String(80))
    party_size: Mapped[int]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default=Status.BOOKED.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    table: Mapped[CafeTable] = relationship()
    user: Mapped[User] = relationship()

    @property
    def status_label(self) -> str:
        return STATUS_LABELS[Status(self.status)]
