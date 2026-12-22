import pytest
from sqlalchemy import select

from app.config import normalize_database_url
from app.models import User


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://", "postgresql+psycopg://"])
def test_database_url_is_normalized(prefix):
    assert normalize_database_url(f"{prefix}u:p@h/d") == "postgresql+psycopg://u:p@h/d"


def test_health_and_headers(app):
    response = app.test_client().get("/health")
    assert response.json == {"status": "ok"}
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_create_admin_command(app, query):
    def run(email, password):
        args = ["create-admin", "--name", "Pablo", "--email", email, "--password", password]
        return app.test_cli_runner().invoke(args=args)

    assert "Administrador creado" in run("P@prueba.example", "clave-larga-1").output
    assert "Ya hay una cuenta" in run("p@prueba.example", "clave-larga-1").output
    assert run("otro@prueba.example", "corta").exit_code == 1
    assert [user.email for user in query(select(User)) if user.is_admin] == ["p@prueba.example"]
