"""Errores del compilador. Todos llevan fase, línea y columna."""
from __future__ import annotations


class CompilerError(Exception):
    phase = "compilador"

    def __init__(self, message: str, line: int | None = None, column: int | None = None):
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column

    def to_dict(self) -> dict:
        return {
            "phase": self.phase,
            "message": self.message,
            "line": self.line,
            "column": self.column,
        }

    def __str__(self) -> str:
        if self.line is not None:
            return f"[{self.phase}] línea {self.line}, columna {self.column}: {self.message}"
        return f"[{self.phase}] {self.message}"


class LexError(CompilerError):
    phase = "lexico"


class ParseError(CompilerError):
    phase = "sintactico"


class SemanticError(CompilerError):
    phase = "semantico"


class SemanticWarning(CompilerError):
    """No detiene la compilación; avisa de algo que podría fallar en ejecución."""

    phase = "semantico"
