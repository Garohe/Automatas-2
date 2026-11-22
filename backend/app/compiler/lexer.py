"""Analizador léxico escrito a mano como autómata finito.

Cada rama de `_scan_token` corresponde a un estado del autómata. El lexer no se
detiene en el primer error: lo registra con su línea y columna, descarta el
lexema problemático y continúa, de modo que el usuario ve todos los errores
léxicos de una sola vez.
"""
from __future__ import annotations

from decimal import Decimal

from .errors import LexError
from .tokens import KEYWORDS, Token, TokenType


def _is_letter(c: str) -> bool:
    return ("a" <= c <= "z") or ("A" <= c <= "Z")


def _is_digit(c: str) -> bool:
    return "0" <= c <= "9"


def _is_id_char(c: str) -> bool:
    return _is_letter(c) or _is_digit(c) or c == "_"


_TWO_CHAR_OPS = {
    ">=": TokenType.GE,
    "<=": TokenType.LE,
    "==": TokenType.EQ,
    "!=": TokenType.NE,
}


class Lexer:
    def __init__(self, source: str):
        self.src = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: list[Token] = []
        self.errors: list[LexError] = []

    # ------------------------------------------------------------------ util
    def _peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.src[i] if i < len(self.src) else ""

    def _advance(self) -> str:
        c = self.src[self.pos]
        self.pos += 1
        if c == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return c

    def _take_while(self, pred) -> str:
        start = self.pos
        while self._peek() and pred(self._peek()):
            self._advance()
        return self.src[start:self.pos]

    def _emit(self, ttype: TokenType, lexeme: str, line: int, col: int, value=None) -> None:
        self.tokens.append(Token(ttype, lexeme, line, col, value))

    def _error(self, message: str, line: int, col: int) -> None:
        self.errors.append(LexError(message, line, col))

    # ------------------------------------------------------------------ API
    def tokenize(self) -> list[Token]:
        while self.pos < len(self.src):
            self._scan_token()
        # Un NEWLINE final no aporta nada: el EOF ya cierra la última sentencia.
        if self.tokens and self.tokens[-1].type == TokenType.NEWLINE:
            self.tokens.pop()
        self._emit(TokenType.EOF, "", self.line, self.col)
        return self.tokens

    # ------------------------------------------------------------ autómata
    def _scan_token(self) -> None:
        c = self._peek()
        line, col = self.line, self.col

        # Estado: espacios en blanco
        if c in (" ", "\t", "\f", "\v"):
            self._advance()
            return

        # Estado: comentario hasta fin de línea
        if c == "#":
            while self._peek() not in ("", "\n", "\r"):
                self._advance()
            return

        # Estado: fin de línea (\n o \r\n). Varios consecutivos se colapsan.
        if c == "\r":
            self._advance()
            if self._peek() == "\n":
                self._advance()
                self._newline(line, col)
            # Un \r suelto se trata como espacio en blanco.
            return
        if c == "\n":
            self._advance()
            self._newline(line, col)
            return

        # Estado: identificador / palabra reservada
        if _is_letter(c):
            lexeme = self._take_while(_is_id_char)
            ttype = KEYWORDS.get(lexeme, TokenType.ID)
            self._emit(ttype, lexeme, line, col, lexeme if ttype == TokenType.ID else None)
            return

        # Estado: número
        if _is_digit(c):
            self._scan_number(line, col)
            return

        # '.5' -> número sin parte entera
        if c == "." and _is_digit(self._peek(1)):
            self._advance()
            digits = self._take_while(_is_digit)
            self._error(f"número mal formado '.{digits}': falta la parte entera", line, col)
            return

        # Estado: cadena
        if c == '"':
            self._scan_string(line, col)
            return

        # Estado: operadores relacionales
        if c in "<>=!":
            self._scan_operator(line, col)
            return

        # Estado de error: carácter fuera del alfabeto
        self._advance()
        if c == "-":
            self._error(
                "carácter inválido '-': el lenguaje no admite números negativos "
                "(el monto siempre es positivo)",
                line, col,
            )
        else:
            self._error(f"carácter inválido '{c}'", line, col)

    def _newline(self, line: int, col: int) -> None:
        # Se colapsan NEWLINE consecutivos y se omiten al inicio del programa.
        if self.tokens and self.tokens[-1].type != TokenType.NEWLINE:
            self._emit(TokenType.NEWLINE, "\\n", line, col)

    def _scan_number(self, line: int, col: int) -> None:
        text = self._take_while(_is_digit)
        if self._peek() == ".":
            if _is_digit(self._peek(1)):
                self._advance()
                text += "." + self._take_while(_is_digit)
            else:
                self._advance()
                self._error(
                    f"número mal formado '{text}.': faltan dígitos después del punto", line, col
                )
                return
        # '1cuenta' es un identificador mal formado, no NUMERO seguido de ID.
        nxt = self._peek()
        if nxt and (_is_letter(nxt) or nxt == "_"):
            rest = self._take_while(_is_id_char)
            self._error(
                f"identificador inválido '{text}{rest}': "
                "un identificador no puede comenzar con un dígito",
                line, col,
            )
            return
        self._emit(TokenType.NUMERO, text, line, col, Decimal(text))

    def _scan_string(self, line: int, col: int) -> None:
        self._advance()  # comilla de apertura
        start = self.pos
        while self._peek() not in ("", '"', "\n", "\r"):
            self._advance()
        if self._peek() != '"':
            self._error("cadena sin cerrar: falta la comilla de cierre", line, col)
            return
        content = self.src[start:self.pos]
        self._advance()  # comilla de cierre
        self._emit(TokenType.CADENA, f'"{content}"', line, col, content)

    def _scan_operator(self, line: int, col: int) -> None:
        c = self._advance()
        two = c + self._peek()
        if two in _TWO_CHAR_OPS:
            self._advance()
            self._emit(_TWO_CHAR_OPS[two], two, line, col)
        elif c == ">":
            self._emit(TokenType.GT, c, line, col)
        elif c == "<":
            self._emit(TokenType.LT, c, line, col)
        elif c == "=":
            self._error("operador inválido '=': para comparar use '=='", line, col)
        else:  # '!'
            self._error("operador inválido '!': solo es válido como '!='", line, col)


def tokenize(source: str) -> tuple[list[Token], list[LexError]]:
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    return tokens, lexer.errors
