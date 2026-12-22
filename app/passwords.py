"""Contraseñas: scrypt, incluido en Werkzeug, con los parámetros que recomienda OWASP."""

from werkzeug.security import check_password_hash, generate_password_hash

MIN_LENGTH = 10
MAX_LENGTH = 128
_METHOD = "scrypt:32768:8:3"  # Unos 32 MB de memoria por intento: caro de adivinar en masa.


def hash_password(password: str) -> str:
    return generate_password_hash(password, method=_METHOD)


_NOBODY = hash_password("esta cuenta no existe")


def matches(password: str, stored: str | None) -> bool:
    """Sin cuenta también se calcula un hash, para que tardar menos no delate que no existe."""
    valid = check_password_hash(stored or _NOBODY, password)
    return valid and stored is not None
