"""Punto de entrada: `flask` y `gunicorn wsgi:app` usan esta aplicación."""

from app import create_app

app = create_app()
