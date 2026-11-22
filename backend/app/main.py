"""Punto de entrada de FastAPI."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import router
from .config import Settings
from .db.connection import build_repository
from .db.repository import Repository
from .services.mailer import Mailer, SmtpMailer


def create_app(
    repository: Repository | None = None,
    mailer: Mailer | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owns_repo = repository is None
        app.state.repo = repository or build_repository(settings)
        app.state.mailer = mailer or SmtpMailer(settings.smtp_host, settings.smtp_port, settings.mail_from)
        yield
        if owns_repo and hasattr(app.state.repo, "close"):
            app.state.repo.close()

    app = FastAPI(
        title="MiniBank",
        description="Compilador de un DSL bancario: léxico, sintáctico, semántico, IR, optimización y VM transaccional.",
        version="2.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
