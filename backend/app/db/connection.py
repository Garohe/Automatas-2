"""Construcción del repositorio según la configuración."""
from __future__ import annotations

from ..config import Settings
from .repository import InMemoryRepository, PostgresRepository, Repository
from .seed import seed_accounts


def build_repository(settings: Settings) -> Repository:
    if settings.repository == "postgres":
        repo = PostgresRepository(settings.database_url)
        repo.open()
        return repo
    # Modo sin base de datos: útil para desarrollo rápido del frontend.
    return InMemoryRepository(seed_accounts())
