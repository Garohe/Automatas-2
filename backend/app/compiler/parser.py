"""Analizador sintáctico por descenso recursivo LL(1).

Cada función `_parse_*` corresponde a una producción de la gramática EBNF.
Cada sentencia se decide por su primer token, así que nunca hay retroceso.

Recuperación de errores en modo pánico por línea: si una sentencia falla, se
registra el error, se descartan tokens hasta el siguiente NEWLINE y se sigue
con la próxima sentencia. Así se reportan todos los errores sintácticos de una
vez.
"""
from __future__ import annotations

from . import ast_nodes as ast
from .errors import ParseError
from .tokens import KEYWORDS, RELATIONAL, Token, TokenType

_SIMPLE_STARTERS = (
    TokenType.DEPOSITAR, TokenType.RETIRAR, TokenType.TRANSFERIR, TokenType.CONSULTAR,
    TokenType.LISTAR, TokenType.BLOQUEAR, TokenType.ACTIVAR, TokenType.NOTIFICAR,
    TokenType.ENVIAR,
)


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        self.errors: list[ParseError] = []

    # ------------------------------------------------------------------ util
    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def _check(self, ttype: TokenType) -> bool:
        return self.current.type == ttype

    def _advance(self) -> Token:
        tok = self.current
        if tok.type != TokenType.EOF:
            self.pos += 1
        return tok

    def _expect(self, ttype: TokenType, what: str) -> Token:
        if not self._check(ttype):
            raise self._error(f"se esperaba {what} pero se encontró {self.current.describe()}")
        return self._advance()

    def _error(self, message: str, tok: Token | None = None) -> ParseError:
        tok = tok or self.current
        return ParseError(message, tok.line, tok.column)

    def _synchronize(self) -> None:
        """Modo pánico: descarta tokens hasta el fin de la línea actual."""
        while not self._check(TokenType.NEWLINE) and not self._check(TokenType.EOF):
            self._advance()

    # ------------------------------------------------------------- gramática
    def parse(self) -> ast.Programa:
        """programa = { NEWLINE } , [ sentencia , { NEWLINE+ , sentencia } ] , { NEWLINE } , EOF"""
        start = self.current
        program = ast.Programa(line=start.line, column=start.column)
        while self._check(TokenType.NEWLINE):
            self._advance()
        while not self._check(TokenType.EOF):
            try:
                program.sentencias.append(self._parse_sentencia())
                if not self._check(TokenType.EOF):
                    self._expect(TokenType.NEWLINE, "fin de línea tras la instrucción")
            except ParseError as err:
                self.errors.append(err)
                self._synchronize()
            while self._check(TokenType.NEWLINE):
                self._advance()
        return program

    def _parse_sentencia(self) -> ast.Sentencia:
        """sentencia = condicional | simple"""
        if self._check(TokenType.SI):
            return self._parse_condicional()
        return self._parse_simple()

    def _parse_simple(self, inside_si: bool = False) -> ast.Sentencia:
        tok = self.current
        handlers = {
            TokenType.DEPOSITAR: self._parse_depositar,
            TokenType.RETIRAR: self._parse_retirar,
            TokenType.TRANSFERIR: self._parse_transferir,
            TokenType.CONSULTAR: self._parse_consultar,
            TokenType.LISTAR: self._parse_listar,
            TokenType.BLOQUEAR: self._parse_bloquear,
            TokenType.ACTIVAR: self._parse_activar,
            TokenType.NOTIFICAR: self._parse_notificar,
            TokenType.ENVIAR: self._parse_correo,
        }
        handler = handlers.get(tok.type)
        if handler:
            return handler()
        if tok.type == TokenType.SI and inside_si:
            raise self._error("no se permiten condicionales anidados: el cuerpo de SI debe ser una instrucción simple")
        if tok.type == TokenType.ID and tok.lexeme.upper() in KEYWORDS:
            raise self._error(
                f"instrucción desconocida '{tok.lexeme}'. ¿Quiso decir '{tok.lexeme.upper()}'? "
                "Las palabras reservadas van en mayúsculas"
            )
        expected = "una instrucción" if not inside_si else "una instrucción simple después de ENTONCES"
        raise self._error(f"se esperaba {expected} pero se encontró {tok.describe()}")

    def _ident(self, what: str = "un identificador de cuenta") -> ast.Identificador:
        tok = self._expect(TokenType.ID, what)
        return ast.Identificador(name=tok.lexeme, line=tok.line, column=tok.column)

    def _number(self, what: str = "un monto numérico") -> ast.Numero:
        tok = self._expect(TokenType.NUMERO, what)
        return ast.Numero(value=tok.value, line=tok.line, column=tok.column)

    def _string(self, what: str) -> ast.Cadena:
        tok = self._expect(TokenType.CADENA, what)
        return ast.Cadena(value=tok.value, line=tok.line, column=tok.column)

    def _parse_depositar(self) -> ast.Depositar:
        """depositar = "DEPOSITAR" , ID , NUMERO"""
        kw = self._advance()
        cuenta = self._ident()
        monto = self._number()
        return ast.Depositar(cuenta=cuenta, monto=monto, line=kw.line, column=kw.column)

    def _parse_retirar(self) -> ast.Retirar:
        """retirar = "RETIRAR" , ID , NUMERO"""
        kw = self._advance()
        cuenta = self._ident()
        monto = self._number()
        return ast.Retirar(cuenta=cuenta, monto=monto, line=kw.line, column=kw.column)

    def _parse_transferir(self) -> ast.Transferir:
        """transferir = "TRANSFERIR" , ID , "A" , ID , NUMERO"""
        kw = self._advance()
        origen = self._ident("la cuenta de origen")
        self._expect(TokenType.A, "'A'")
        destino = self._ident("la cuenta de destino")
        monto = self._number()
        return ast.Transferir(origen=origen, destino=destino, monto=monto, line=kw.line, column=kw.column)

    def _parse_consultar(self) -> ast.Consultar:
        """consultar = "CONSULTAR" , ID"""
        kw = self._advance()
        return ast.Consultar(cuenta=self._ident(), line=kw.line, column=kw.column)

    def _parse_listar(self) -> ast.ListarCuentas:
        """listar = "LISTAR" , "CUENTAS\""""
        kw = self._advance()
        self._expect(TokenType.CUENTAS, "'CUENTAS'")
        return ast.ListarCuentas(line=kw.line, column=kw.column)

    def _parse_bloquear(self) -> ast.Bloquear:
        """bloquear = "BLOQUEAR" , ID"""
        kw = self._advance()
        return ast.Bloquear(cuenta=self._ident(), line=kw.line, column=kw.column)

    def _parse_activar(self) -> ast.Activar:
        """activar = "ACTIVAR" , ID"""
        kw = self._advance()
        return ast.Activar(cuenta=self._ident(), line=kw.line, column=kw.column)

    def _parse_notificar(self) -> ast.Notificar:
        """notificar = "NOTIFICAR" , CADENA"""
        kw = self._advance()
        return ast.Notificar(mensaje=self._string("un mensaje entre comillas"), line=kw.line, column=kw.column)

    def _parse_correo(self) -> ast.EnviarCorreo:
        """correo = "ENVIAR" , "CORREO" , "A" , CADENA , "MENSAJE" , CADENA"""
        kw = self._advance()
        self._expect(TokenType.CORREO, "'CORREO'")
        self._expect(TokenType.A, "'A'")
        destinatario = self._string("el correo del destinatario entre comillas")
        self._expect(TokenType.MENSAJE, "'MENSAJE'")
        mensaje = self._string("el mensaje entre comillas")
        return ast.EnviarCorreo(destinatario=destinatario, mensaje=mensaje, line=kw.line, column=kw.column)

    def _parse_condicional(self) -> ast.Condicional:
        """condicional = "SI" , ID , operador , NUMERO , "ENTONCES" , simple"""
        kw = self._advance()
        cuenta = self._ident()
        op_tok = self.current
        if op_tok.type not in RELATIONAL:
            raise self._error(
                f"se esperaba un operador relacional (>, <, >=, <=, ==, !=) pero se encontró {op_tok.describe()}"
            )
        self._advance()
        valor = self._number("un valor numérico para comparar")
        self._expect(TokenType.ENTONCES, "'ENTONCES'")
        cuerpo = self._parse_simple(inside_si=True)
        return ast.Condicional(
            cuenta=cuenta, operador=RELATIONAL[op_tok.type], valor=valor, cuerpo=cuerpo,
            line=kw.line, column=kw.column,
        )


def parse(tokens: list[Token]) -> tuple[ast.Programa, list[ParseError]]:
    parser = Parser(tokens)
    program = parser.parse()
    return program, parser.errors
