import os

import pytest
from fastapi.testclient import TestClient

from app.compiler.pipeline import compile_source
from app.compiler.symbol_table import SymbolTable
from app.db.repository import InMemoryRepository
from app.db.seed import seed_accounts
from app.main import create_app
from app.services.mailer import FakeMailer
from app.vm.machine import VirtualMachine


@pytest.fixture
def symbols() -> SymbolTable:
    return SymbolTable(seed_accounts())


@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository(seed_accounts())


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def compile_ok(symbols):
    def _compile(src: str):
        result = compile_source(src, symbols)
        assert result.success, [str(e) for e in result.errors]
        return result

    return _compile


@pytest.fixture
def run(repo, mailer):
    """Compila contra el estado actual del repo y ejecuta (optimizado por defecto)."""

    def _run(src: str, optimize: bool = True):
        result = compile_source(src, repo.load_symbol_table())
        assert result.success, [str(e) for e in result.errors]
        code = result.ir_optimized if optimize else result.ir
        return VirtualMachine(repo, mailer).run(code, src)

    return _run


@pytest.fixture
def client(repo, mailer):
    app = create_app(repository=repo, mailer=mailer)
    with TestClient(app) as c:
        yield c


def balances(repo) -> dict:
    return {a["identificador"]: a["saldo"] for a in repo.list_accounts()}


def states(repo) -> dict:
    return {a["identificador"]: a["estado"] for a in repo.list_accounts()}


requires_postgres = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL no definida"
)
