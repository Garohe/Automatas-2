"""Orquesta las fases del compilador y conserva cada artefacto intermedio.

léxico -> sintáctico -> semántico -> generación de IR -> optimización

La compilación se detiene en la primera fase que reporte errores (cada fase
reporta *todos* sus errores), porque las fases siguientes dependen de una
entrada válida y solo producirían errores en cascada.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import ast_nodes as ast
from .codegen import generate
from .errors import CompilerError
from .ir import Instr
from .lexer import tokenize
from .optimizer import OptimizationReport, optimize
from .parser import parse
from .semantic import analyze
from .symbol_table import SymbolTable
from .tokens import Token


@dataclass
class CompilationResult:
    source: str
    success: bool = False
    stage: str = "lexico"  # fase en la que se detuvo, o "completo"
    tokens: list[Token] = field(default_factory=list)
    ast: ast.Programa | None = None
    ir: list[Instr] = field(default_factory=list)
    ir_optimized: list[Instr] = field(default_factory=list)
    report: OptimizationReport | None = None
    errors: list[CompilerError] = field(default_factory=list)
    warnings: list[CompilerError] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "stage": self.stage,
            "tokens": [t.to_dict() for t in self.tokens],
            "ast": self.ast.to_dict() if self.ast else None,
            "ir": [i.to_dict() for i in self.ir],
            "ir_optimized": [i.to_dict() for i in self.ir_optimized],
            "optimization_report": self.report.to_dict() if self.report else None,
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings],
        }


def compile_source(source: str, symbols: SymbolTable) -> CompilationResult:
    result = CompilationResult(source=source)

    result.tokens, lex_errors = tokenize(source)
    if lex_errors:
        result.errors = list(lex_errors)
        return result

    result.stage = "sintactico"
    result.ast, parse_errors = parse(result.tokens)
    if parse_errors:
        result.errors = list(parse_errors)
        return result

    result.stage = "semantico"
    sem_errors, warnings = analyze(result.ast, symbols)
    result.warnings = list(warnings)
    if sem_errors:
        result.errors = list(sem_errors)
        return result

    result.stage = "codigo_intermedio"
    result.ir = generate(result.ast)

    result.stage = "optimizacion"
    result.ir_optimized, result.report = optimize(result.ir, symbols)

    result.stage = "completo"
    result.success = True
    return result
