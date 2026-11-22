"""Endpoints HTTP."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from ..compiler.pipeline import compile_source
from ..db.repository import Repository
from ..services.mailer import Mailer
from ..vm.machine import VirtualMachine
from .schemas import CompileResponse, ExecuteRequest, ExecuteResponse, HealthResponse, SourceRequest

router = APIRouter()


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def get_mailer(request: Request) -> Mailer:
    return request.app.state.mailer


@router.get("/health", response_model=HealthResponse, tags=["sistema"])
def health(repo: Repository = Depends(get_repo)):
    ok = repo.ping()
    return {
        "status": "ok" if ok else "degradado",
        "repository": type(repo).__name__,
        "database": ok,
    }


@router.post("/compile", response_model=CompileResponse, tags=["compilador"])
def compile_program(body: SourceRequest, repo: Repository = Depends(get_repo)):
    """Ejecuta todas las fases del compilador sin tocar la base de datos.

    Devuelve tokens, AST, IR, IR optimizado y el reporte de optimización. Los
    errores de compilación son una respuesta normal (`success: false`), no un
    error HTTP.
    """
    return compile_source(body.source, repo.load_symbol_table()).to_dict()


@router.post("/execute", response_model=ExecuteResponse, tags=["compilador"])
def execute_program(
    body: ExecuteRequest,
    repo: Repository = Depends(get_repo),
    mailer: Mailer = Depends(get_mailer),
):
    """Compila y, si no hay errores, ejecuta el programa en una transacción."""
    result = compile_source(body.source, repo.load_symbol_table())
    response = {"compilation": result.to_dict(), "execution": None, "optimized": body.optimize}
    if result.success:
        code = result.ir_optimized if body.optimize else result.ir
        response["execution"] = VirtualMachine(repo, mailer).run(code, body.source).to_dict()
    return response


@router.get("/accounts", tags=["datos"])
def accounts(repo: Repository = Depends(get_repo)):
    return repo.list_accounts()


@router.get("/transactions", tags=["datos"])
def transactions(limit: int = Query(100, ge=1, le=1000), repo: Repository = Depends(get_repo)):
    return repo.list_transactions(limit)


@router.get("/notifications", tags=["datos"])
def notifications(limit: int = Query(100, ge=1, le=1000), repo: Repository = Depends(get_repo)):
    return repo.list_notifications(limit)


@router.get("/executions", tags=["datos"])
def executions(limit: int = Query(50, ge=1, le=500), repo: Repository = Depends(get_repo)):
    return repo.list_executions(limit)
