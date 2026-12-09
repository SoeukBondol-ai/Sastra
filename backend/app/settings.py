"""Explicit browser origins for the separate frontend application."""

import os
from urllib.parse import urlsplit

DEFAULT_FRONTEND_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"


def cors_origins() -> list[str]:
    value = os.environ.get("SASTRA_CORS_ORIGINS", DEFAULT_FRONTEND_ORIGINS)
    origins = list(
        dict.fromkeys(origin.strip() for origin in value.split(",") if origin.strip())
    )
    for origin in origins:
        try:
            parsed = urlsplit(origin)
            valid = (
                parsed.scheme in {"http", "https"}
                and parsed.hostname is not None
                and parsed.username is None
                and parsed.password is None
                and not parsed.path
                and not parsed.query
                and not parsed.fragment
                and parsed.port != 0
                and "*" not in origin
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("SASTRA_CORS_ORIGINS must contain HTTP(S) origins only.")
    return origins
