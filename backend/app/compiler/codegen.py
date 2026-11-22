"""Generación de código intermedio: AST -> lista de instrucciones TAC.

Cada sentencia produce un bloque fijo de instrucciones (ver especificación,
sección 2.4). Los temporales se nombran t1, t2, … y las etiquetas L1, L2, …
"""
from __future__ import annotations

from . import ast_nodes as ast
from .ir import Instr, Op


class CodeGenerator:
    def __init__(self) -> None:
        self.code: list[Instr] = []
        self._temps = 0
        self._labels = 0

    def _temp(self) -> str:
        self._temps += 1
        return f"t{self._temps}"

    def _label(self) -> str:
        self._labels += 1
        return f"L{self._labels}"

    def _emit(self, op: Op, *args, line: int | None = None) -> None:
        self.code.append(Instr(op, tuple(args), line))

    # ------------------------------------------------------------------ API
    def generate(self, program: ast.Programa) -> list[Instr]:
        for stmt in program.sentencias:
            self._gen(stmt)
        self._emit(Op.HALT)
        return self.code

    def _gen(self, node: ast.Sentencia) -> None:
        getattr(self, f"_gen_{type(node).__name__}")(node)

    # ------------------------------------------------------------ sentencias
    def _gen_Depositar(self, n: ast.Depositar) -> None:
        c, m, ln = n.cuenta.name, n.monto.value, n.line
        self._emit(Op.CHECK_ACTIVE, c, line=ln)
        self._emit(Op.ADD_FUNDS, c, m, line=ln)
        self._emit(Op.LOG_TX, "DEPOSITO", None, c, m, line=ln)

    def _gen_Retirar(self, n: ast.Retirar) -> None:
        c, m, ln = n.cuenta.name, n.monto.value, n.line
        self._emit(Op.CHECK_ACTIVE, c, line=ln)
        self._emit(Op.CHECK_BALANCE, c, m, line=ln)
        self._emit(Op.SUB_FUNDS, c, m, line=ln)
        self._emit(Op.LOG_TX, "RETIRO", c, None, m, line=ln)

    def _gen_Transferir(self, n: ast.Transferir) -> None:
        o, d, m, ln = n.origen.name, n.destino.name, n.monto.value, n.line
        self._emit(Op.CHECK_ACTIVE, o, line=ln)
        self._emit(Op.CHECK_ACTIVE, d, line=ln)
        self._emit(Op.CHECK_BALANCE, o, m, line=ln)
        self._emit(Op.SUB_FUNDS, o, m, line=ln)
        self._emit(Op.ADD_FUNDS, d, m, line=ln)
        self._emit(Op.LOG_TX, "TRANSFERENCIA", o, d, m, line=ln)

    def _gen_Consultar(self, n: ast.Consultar) -> None:
        self._emit(Op.QUERY_ACCOUNT, n.cuenta.name, line=n.line)

    def _gen_ListarCuentas(self, n: ast.ListarCuentas) -> None:
        self._emit(Op.LIST_ACCOUNTS, line=n.line)

    def _gen_Bloquear(self, n: ast.Bloquear) -> None:
        self._emit(Op.SET_STATE, n.cuenta.name, "BLOQUEADA", line=n.line)
        self._emit(Op.LOG_TX, "BLOQUEO", n.cuenta.name, None, None, line=n.line)

    def _gen_Activar(self, n: ast.Activar) -> None:
        self._emit(Op.SET_STATE, n.cuenta.name, "ACTIVA", line=n.line)
        self._emit(Op.LOG_TX, "ACTIVACION", n.cuenta.name, None, None, line=n.line)

    def _gen_Notificar(self, n: ast.Notificar) -> None:
        self._emit(Op.NOTIFY, n.mensaje.value, line=n.line)

    def _gen_EnviarCorreo(self, n: ast.EnviarCorreo) -> None:
        self._emit(Op.SEND_EMAIL, n.destinatario.value, n.mensaje.value, line=n.line)

    def _gen_Condicional(self, n: ast.Condicional) -> None:
        t_bal, t_cond, end = self._temp(), self._temp(), self._label()
        self._emit(Op.LOAD_BAL, t_bal, n.cuenta.name, line=n.line)
        self._emit(Op.COMPARE, t_cond, t_bal, n.operador, n.valor.value, line=n.line)
        self._emit(Op.JUMP_IF_FALSE, t_cond, end, line=n.line)
        self._gen(n.cuerpo)
        self._emit(Op.LABEL, end, line=n.line)


def generate(program: ast.Programa) -> list[Instr]:
    return CodeGenerator().generate(program)
