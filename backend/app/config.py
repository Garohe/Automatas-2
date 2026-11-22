"""Configuración leída de variables de entorno."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", "localhost"))
    smtp_port: int = field(default_factory=lambda: int(os.getenv("SMTP_PORT", "1025")))
    mail_from: str = field(default_factory=lambda: os.getenv("MAIL_FROM", "minibank@minibank.local"))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
            if o.strip()
        ]
    )
    # "postgres" si hay DATABASE_URL; "memory" en caso contrario (o si se fuerza)
    repository: str = field(
        default_factory=lambda: os.getenv("REPOSITORY") or ("postgres" if os.getenv("DATABASE_URL") else "memory")
    )
