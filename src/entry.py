"""Cloudflare Python Worker entry point. The API itself is in jobfraud/api.py."""

from workers import asgi

from jobfraud.api import app

Default = asgi.entrypoint(app)
