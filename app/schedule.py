"""Horario de la cafetería y cuentas de fechas. Para otro negocio, cambia estas constantes."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("America/Mexico_City")
OPENS = time(8, 0)
CLOSES = time(21, 0)
SLOT = timedelta(minutes=30)
STAY = timedelta(minutes=90)
MAX_DAYS_AHEAD = 30

MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()
WEEKDAYS = "lunes martes miércoles jueves viernes sábado domingo".split()


def _steps(until: time) -> list[time]:
    day = date(2000, 1, 1)
    moment, last = datetime.combine(day, OPENS), datetime.combine(day, until)
    result = []
    while moment <= last:
        result.append(moment.time())
        moment += SLOT
    return result


HALF_HOURS = _steps(CLOSES)[:-1]
START_TIMES = _steps((datetime.combine(date(2000, 1, 1), CLOSES) - STAY).time())


def now() -> datetime:
    return datetime.now(TIMEZONE)


def at(day: date, hour: time) -> datetime:
    return datetime.combine(day, hour, tzinfo=TIMEZONE)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    return at(day, time.min), at(day + timedelta(days=1), time.min)


def next_start() -> datetime:
    """La próxima hora que se puede reservar, hoy o mañana."""
    current = now()
    for hour in START_TIMES:
        if at(current.date(), hour) > current:
            return at(current.date(), hour)
    return at(current.date() + timedelta(days=1), START_TIMES[0])


def problem_with(day: date, hour: time) -> str | None:
    current = now()
    if hour not in START_TIMES:
        return "Elige una de las horas de la lista."
    if at(day, hour) <= current:
        return "Esa hora ya pasó. Elige una más tarde."
    if day > current.date() + timedelta(days=MAX_DAYS_AHEAD):
        return f"Solo se puede reservar con {MAX_DAYS_AHEAD} días de anticipación."
    return None


def long_date(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]}"


def column_of(moment: datetime) -> int:
    """Columna de la agenda (una cada media hora). Lo que quede fuera del horario va al borde."""
    local = moment.astimezone(TIMEZONE)
    minutes = (local.hour - OPENS.hour) * 60 + local.minute - OPENS.minute
    return min(max(0, minutes // 30), len(HALF_HOURS) - STAY // timedelta(minutes=30))
