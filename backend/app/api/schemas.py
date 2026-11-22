"""Modelos Pydantic de entrada y salida de la API."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

EXAMPLE_PROGRAM = (
    "DEPOSITAR cuenta1 500\n"
    "TRANSFERIR cuenta1 A cuenta2 100\n"
    'SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto"\n'
)


class SourceRequest(BaseModel):
    source: str = Field(..., max_length=20_000, examples=[EXAMPLE_PROGRAM])


class ExecuteRequest(SourceRequest):
    optimize: bool = Field(True, description="Ejecutar el IR optimizado (True) o el original (False)")


class CompilerErrorOut(BaseModel):
    phase: str
    message: str
    line: Optional[int] = None
    column: Optional[int] = None


class InstrOut(BaseModel):
    op: str
    args: list[Any]
    line: Optional[int] = None
    source_lines: list[int] = []
    text: str


class CompileResponse(BaseModel):
    success: bool
    stage: str
    tokens: list[dict[str, Any]]
    ast: Optional[dict[str, Any]] = None
    ir: list[InstrOut]
    ir_optimized: list[InstrOut]
    optimization_report: Optional[dict[str, Any]] = None
    errors: list[CompilerErrorOut]
    warnings: list[CompilerErrorOut]


class ExecutionOut(BaseModel):
    ejecucion_id: str
    status: str
    trace: list[dict[str, Any]]
    error: Optional[CompilerErrorOut] = None
    effects: list[dict[str, Any]]
    accounts: list[dict[str, Any]]


class ExecuteResponse(BaseModel):
    compilation: CompileResponse
    execution: Optional[ExecutionOut] = None
    optimized: bool


class HealthResponse(BaseModel):
    status: str
    repository: str
    database: bool
