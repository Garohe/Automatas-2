"""Definición de tokens y palabras reservadas del DSL de MiniBank."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class TokenType(str, Enum):
    # Palabras reservadas
    DEPOSITAR = "DEPOSITAR"
    RETIRAR = "RETIRAR"
    TRANSFERIR = "TRANSFERIR"
    CONSULTAR = "CONSULTAR"
    LISTAR = "LISTAR"
    CUENTAS = "CUENTAS"
    BLOQUEAR = "BLOQUEAR"
    ACTIVAR = "ACTIVAR"
    NOTIFICAR = "NOTIFICAR"
    ENVIAR = "ENVIAR"
    CORREO = "CORREO"
    MENSAJE = "MENSAJE"
    SI = "SI"
    ENTONCES = "ENTONCES"
    A = "A"
    # Literales e identificadores
    ID = "ID"
    NUMERO = "NUMERO"
    CADENA = "CADENA"
    # Operadores relacionales
    GT = "GT"
    LT = "LT"
    GE = "GE"
    LE = "LE"
    EQ = "EQ"
    NE = "NE"
    # Estructura
    NEWLINE = "NEWLINE"
    EOF = "EOF"


KEYWORDS: dict[str, TokenType] = {
    t.value: t
    for t in (
        TokenType.DEPOSITAR, TokenType.RETIRAR, TokenType.TRANSFERIR, TokenType.CONSULTAR,
        TokenType.LISTAR, TokenType.CUENTAS, TokenType.BLOQUEAR, TokenType.ACTIVAR,
        TokenType.NOTIFICAR, TokenType.ENVIAR, TokenType.CORREO, TokenType.MENSAJE,
        TokenType.SI, TokenType.ENTONCES, TokenType.A,
    )
}

RELATIONAL: dict[TokenType, str] = {
    TokenType.GT: ">",
    TokenType.LT: "<",
    TokenType.GE: ">=",
    TokenType.LE: "<=",
    TokenType.EQ: "==",
    TokenType.NE: "!=",
}


@dataclass(frozen=True)
class Token:
    type: TokenType
    lexeme: str
    line: int
    column: int
    value: Decimal | str | None = None

    def to_dict(self) -> dict:
        value = self.value
        if isinstance(value, Decimal):
            value = str(value)
        return {
            "type": self.type.value,
            "lexeme": self.lexeme,
            "value": value,
            "line": self.line,
            "column": self.column,
        }

    def describe(self) -> str:
        """Descripción legible para los mensajes de error."""
        if self.type == TokenType.EOF:
            return "fin de la entrada"
        if self.type == TokenType.NEWLINE:
            return "fin de línea"
        return f"'{self.lexeme}'"
