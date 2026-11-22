"""Análisis semántico.

Recorre el AST validando las reglas S1–S7 contra una COPIA de la tabla de
símbolos, sobre la que simula el efecto de cada instrucción:

* En código incondicional, saldo y estado de cada cuenta se conocen con
  exactitud tras cada instrucción. Por eso `RETIRAR cuenta1 6000` (saldo 5000)
  o `BLOQUEAR c` seguido de `DEPOSITAR c 5` fallan ya en compilación.
* Dentro del cuerpo de un `SI` no se sabe si la instrucción se ejecutará. Si
  violaría S5/S6, se emite una ADVERTENCIA (no un error), y después del `SI`
  el saldo/estado afectado pasa a ser *desconocido*. A partir de ahí, la VM es
  la que revalida con `CHECK_ACTIVE` / `CHECK_BALANCE`.

Las reglas que no dependen del estado dinámico (existencia, monto, permisos,
origen != destino, formato de email) siempre son errores, incluso dentro de SI.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from decimal import Decimal

from . import ast_nodes as ast
from .errors import SemanticError, SemanticWarning
from .symbol_table import AccountSymbol, SymbolTable

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
MAX_MONTO = Decimal("999999999999.99")  # NUMERIC(14,2)


@dataclass
class _SimState:
    saldo: Decimal | None  # None = desconocido
    estado: str | None  # None = desconocido


def _fmt(d: Decimal) -> str:
    return f"{d:.2f}"


class SemanticAnalyzer:
    def __init__(self, symbols: SymbolTable):
        self.symbols = symbols.copy()
        self.sim: dict[str, _SimState] = {
            a.identificador: _SimState(a.saldo, a.estado) for a in self.symbols.accounts()
        }
        self.errors: list[SemanticError] = []
        self.warnings: list[SemanticWarning] = []
        self.in_conditional = False

    # ------------------------------------------------------------------ API
    def analyze(self, program: ast.Programa) -> tuple[list[SemanticError], list[SemanticWarning]]:
        for stmt in program.sentencias:
            self._visit(stmt)
        return self.errors, self.warnings

    # --------------------------------------------------------------- utilidades
    def _error(self, rule: str, msg: str, node: ast.Node) -> None:
        self.errors.append(SemanticError(f"{rule}: {msg}", node.line, node.column))

    def _warn(self, rule: str, msg: str, node: ast.Node) -> None:
        self.warnings.append(SemanticWarning(f"{rule}: {msg}", node.line, node.column))

    def _dynamic_violation(self, rule: str, msg: str, node: ast.Node) -> None:
        """S5/S6: error en código incondicional, advertencia dentro de SI."""
        if self.in_conditional:
            self._warn(rule, f"si la condición se cumple, la ejecución fallará: {msg}", node)
        else:
            self._error(rule, msg, node)

    def _account(self, ident: ast.Identificador) -> AccountSymbol | None:
        acc = self.symbols.lookup(ident.name)
        if acc is None:
            msg = f"la cuenta '{ident.name}' no existe en la tabla de símbolos"
            close = difflib.get_close_matches(ident.name, self.symbols.names(), n=1)
            if close:
                msg += f". ¿Quiso decir '{close[0]}'?"
            self._error("S1", msg, ident)
        return acc

    def _check_number(self, num: ast.Numero, must_be_positive: bool = True) -> bool:
        ok = True
        if must_be_positive and num.value <= 0:
            self._error("S2", f"el monto debe ser mayor que 0 (se encontró {num.value})", num)
            ok = False
        if num.value.as_tuple().exponent < -2:
            self._error("S2", f"el monto {num.value} tiene más de 2 decimales", num)
            ok = False
        if num.value > MAX_MONTO:
            self._error("S2", f"el monto {num.value} excede el máximo permitido ({MAX_MONTO})", num)
            ok = False
        return ok

    def _check_permission(self, acc: AccountSymbol, op: str, node: ast.Node, label: str | None = None) -> bool:
        if op not in acc.operaciones_permitidas:
            label = label or op
            self._error(
                "S4",
                f"la cuenta '{acc.identificador}' ({acc.tipo}) no permite la operación {label}",
                node,
            )
            return False
        return True

    def _check_active(self, acc: AccountSymbol, op: str, node: ast.Node) -> bool:
        estado = self.sim[acc.identificador].estado
        if estado == "BLOQUEADA":
            self._dynamic_violation(
                "S5", f"la cuenta '{acc.identificador}' está BLOQUEADA y no admite {op}", node
            )
            return False
        return True

    def _check_funds(self, acc: AccountSymbol, monto: Decimal, node: ast.Node) -> bool:
        saldo = self.sim[acc.identificador].saldo
        if saldo is None:
            return True  # desconocido: lo revalida CHECK_BALANCE en la VM
        if saldo - monto < -acc.limite_sobregiro:
            limite = (
                f"sobregiro permitido {_fmt(acc.limite_sobregiro)}"
                if acc.limite_sobregiro > 0
                else "sin sobregiro"
            )
            self._dynamic_violation(
                "S6",
                f"fondos insuficientes en '{acc.identificador}': saldo {_fmt(saldo)}, "
                f"se intenta retirar {_fmt(monto)} ({limite})",
                node,
            )
            return False
        return True

    def _apply_delta(self, name: str, delta: Decimal) -> None:
        st = self.sim[name]
        if self.in_conditional:
            st.saldo = None
        elif st.saldo is not None:
            st.saldo += delta

    def _apply_state(self, name: str, estado: str) -> None:
        self.sim[name].estado = None if self.in_conditional else estado

    # ----------------------------------------------------------------- visitas
    def _visit(self, node: ast.Sentencia) -> None:
        method = getattr(self, f"_visit_{type(node).__name__}")
        method(node)

    def _visit_Depositar(self, node: ast.Depositar) -> None:
        acc = self._account(node.cuenta)
        ok = self._check_number(node.monto)
        if acc is None:
            return
        ok &= self._check_permission(acc, "DEPOSITAR", node.cuenta)
        ok &= self._check_active(acc, "DEPOSITAR", node.cuenta)
        if ok:
            self._apply_delta(acc.identificador, node.monto.value)

    def _visit_Retirar(self, node: ast.Retirar) -> None:
        acc = self._account(node.cuenta)
        ok = self._check_number(node.monto)
        if acc is None:
            return
        ok &= self._check_permission(acc, "RETIRAR", node.cuenta)
        ok &= self._check_active(acc, "RETIRAR", node.cuenta)
        if ok and self._check_funds(acc, node.monto.value, node.monto):
            self._apply_delta(acc.identificador, -node.monto.value)

    def _visit_Transferir(self, node: ast.Transferir) -> None:
        origen = self._account(node.origen)
        destino = self._account(node.destino)
        ok = self._check_number(node.monto)
        if node.origen.name == node.destino.name:
            self._error("S3", f"la cuenta de origen y la de destino son la misma ('{node.origen.name}')", node.destino)
            return
        if origen is None or destino is None:
            return
        ok &= self._check_permission(origen, "TRANSFERIR_ORIGEN", node.origen, "TRANSFERIR (como origen)")
        ok &= self._check_permission(destino, "TRANSFERIR_DESTINO", node.destino, "TRANSFERIR (como destino)")
        ok &= self._check_active(origen, "TRANSFERIR", node.origen)
        ok &= self._check_active(destino, "TRANSFERIR", node.destino)
        if ok and self._check_funds(origen, node.monto.value, node.monto):
            self._apply_delta(origen.identificador, -node.monto.value)
            self._apply_delta(destino.identificador, node.monto.value)

    def _visit_Consultar(self, node: ast.Consultar) -> None:
        self._account(node.cuenta)

    def _visit_ListarCuentas(self, node: ast.ListarCuentas) -> None:
        pass

    def _visit_Bloquear(self, node: ast.Bloquear) -> None:
        acc = self._account(node.cuenta)
        if acc is None:
            return
        if not self.in_conditional and self.sim[acc.identificador].estado == "BLOQUEADA":
            self._warn("S5", f"la cuenta '{acc.identificador}' ya está BLOQUEADA", node.cuenta)
        self._apply_state(acc.identificador, "BLOQUEADA")

    def _visit_Activar(self, node: ast.Activar) -> None:
        acc = self._account(node.cuenta)
        if acc is None:
            return
        if not self.in_conditional and self.sim[acc.identificador].estado == "ACTIVA":
            self._warn("S5", f"la cuenta '{acc.identificador}' ya está ACTIVA", node.cuenta)
        self._apply_state(acc.identificador, "ACTIVA")

    def _visit_Notificar(self, node: ast.Notificar) -> None:
        if not node.mensaje.value.strip():
            self._error("S7", "el mensaje de la notificación está vacío", node.mensaje)

    def _visit_EnviarCorreo(self, node: ast.EnviarCorreo) -> None:
        email = node.destinatario.value
        if not EMAIL_RE.match(email):
            self._error("S7", f"'{email}' no es un correo válido (formato local@dominio.tld)", node.destinatario)
        if not node.mensaje.value.strip():
            self._error("S7", "el mensaje del correo está vacío", node.mensaje)

    def _visit_Condicional(self, node: ast.Condicional) -> None:
        self._account(node.cuenta)
        self._check_number(node.valor, must_be_positive=False)
        self.in_conditional = True
        try:
            self._visit(node.cuerpo)
        finally:
            self.in_conditional = False


def analyze(program: ast.Programa, symbols: SymbolTable):
    return SemanticAnalyzer(symbols).analyze(program)
