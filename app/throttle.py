"""Freno a quien adivina contraseñas: cada fallo de más duplica la espera."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert

from app.extensions import db
from app.models import LoginThrottle

FREE_ATTEMPTS = 5
FIRST_WAIT = timedelta(seconds=30)
MAX_WAIT = timedelta(minutes=15)
FORGET_AFTER = timedelta(hours=1)


def wait_after(failures: int) -> timedelta:
    if failures < FREE_ATTEMPTS:
        return timedelta(0)
    return min(FIRST_WAIT * 2 ** min(failures - FREE_ATTEMPTS, 10), MAX_WAIT)


def seconds_left(email: str) -> int:
    row = db.session.get(LoginThrottle, email)
    if row is None:
        return 0
    left = row.last_failure_at + wait_after(row.failures) - datetime.now(UTC)
    return max(0, int(left.total_seconds()) + 1) if left > timedelta(0) else 0


def record_failure(email: str) -> None:
    now = datetime.now(UTC)
    # Una sola instrucción: dos fallos simultáneos cuentan como dos.
    db.session.execute(
        insert(LoginThrottle)
        .values(email=email, failures=1, last_failure_at=now)
        .on_conflict_do_update(
            index_elements=[LoginThrottle.email],
            set_={
                "failures": case(
                    (LoginThrottle.last_failure_at < now - FORGET_AFTER, 1),
                    else_=LoginThrottle.failures + 1,
                ),
                "last_failure_at": now,
            },
        )
    )
    db.session.commit()


def clear(email: str) -> None:
    old = LoginThrottle.last_failure_at < datetime.now(UTC) - FORGET_AFTER
    db.session.execute(delete(LoginThrottle).where((LoginThrottle.email == email) | old))
