"""Optimizador del IR.

Aplica tres transformaciones hasta llegar a un punto fijo. Cada aplicación
queda registrada en el reporte con su justificación.

1. Fusión de fondos
   ``CHECK_ACTIVE c; ADD_FUNDS c,a; LOG_TX DEPOSITO,_,c,a`` seguido de otro
   depósito sobre ``c`` se reduce a un único depósito de ``a+b``. Con retiros,
   ``CHECK_BALANCE c,a+b`` falla exactamente cuando fallaría alguno de los dos
   retiros originales (a, b > 0, por lo que saldo-a-b >= -lim implica
   saldo-a >= -lim). Como cualquier TRAP revierte TODO el programa, el estado
   observable final es el mismo. Solo se fusionan grupos ADYACENTES, así que
   nunca se cruza un LOAD_BAL, QUERY_ACCOUNT, LABEL, JUMP_IF_FALSE, NOTIFY ni
   SEND_EMAIL. Consecuencia visible: el log registra un solo movimiento neto.

2. Eliminación de condicionales decidibles (código muerto)
   El invariante de la base de datos ``saldo >= -limite_sobregiro`` (CHECK
   ``chk_saldo_sobregiro``) acota el saldo por abajo en TODO momento, con
   independencia del snapshot. Si con esa cota la condición es siempre falsa,
   el bloque completo es inalcanzable y se elimina; si es siempre verdadera,
   se eliminan la comparación, el salto y la etiqueta y se conserva el cuerpo.
   Nunca se usa el saldo del snapshot, porque puede cambiar entre la
   compilación y la ejecución.

3. Consultas redundantes
   Un ``QUERY_ACCOUNT c`` repetido sin escrituras sobre ``c`` ni saltos o
   etiquetas en medio produce exactamente la misma información, y lo mismo
   un ``LIST_ACCOUNTS`` sin ninguna escritura en medio. Se elimina el segundo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .ir import CONTROL_FLOW, WRITES_ACCOUNT, Instr, Op, format_amount
from .symbol_table import SymbolTable


@dataclass
class OptimizationEntry:
    optimizacion: str
    descripcion: str
    justificacion: str
    lineas: list[int]
    antes: list[str]
    despues: list[str]

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class OptimizationReport:
    entries: list[OptimizationEntry] = field(default_factory=list)
    instrucciones_antes: int = 0
    instrucciones_despues: int = 0

    def to_dict(self) -> dict:
        return {
            "instrucciones_antes": self.instrucciones_antes,
            "instrucciones_despues": self.instrucciones_despues,
            "eliminadas": self.instrucciones_antes - self.instrucciones_despues,
            "optimizaciones": [e.to_dict() for e in self.entries],
        }


# ------------------------------------------------------------ patrones IR
def _match_deposit(code: list[Instr], i: int) -> tuple[str, Decimal] | None:
    if i + 2 >= len(code):
        return None
    a, b, c = code[i], code[i + 1], code[i + 2]
    if (
        a.op == Op.CHECK_ACTIVE
        and b.op == Op.ADD_FUNDS and b.args[0] == a.args[0]
        and c.op == Op.LOG_TX and c.args[0] == "DEPOSITO" and c.args[2] == a.args[0]
    ):
        return a.args[0], b.args[1]
    return None


def _match_withdraw(code: list[Instr], i: int) -> tuple[str, Decimal] | None:
    if i + 3 >= len(code):
        return None
    a, b, c, d = code[i : i + 4]
    acc = a.args[0] if a.args else None
    if (
        a.op == Op.CHECK_ACTIVE
        and b.op == Op.CHECK_BALANCE and b.args[0] == acc
        and c.op == Op.SUB_FUNDS and c.args[0] == acc and c.args[1] == b.args[1]
        and d.op == Op.LOG_TX and d.args[0] == "RETIRO" and d.args[1] == acc
    ):
        return acc, c.args[1]
    return None


def _decide(op: str, value: Decimal, lower: Decimal) -> bool | None:
    """Con saldo ∈ [lower, +∞), ¿`saldo op value` es constante? None = no decidible."""
    if op == ">":
        return True if lower > value else None
    if op == ">=":
        return True if lower >= value else None
    if op == "<":
        return False if lower >= value else None
    if op == "<=":
        return False if lower > value else None
    if op == "==":
        return False if lower > value else None
    if op == "!=":
        return True if lower > value else None
    return None


class Optimizer:
    def __init__(self, symbols: SymbolTable):
        self.symbols = symbols
        self.report = OptimizationReport()

    def optimize(self, code: list[Instr]) -> tuple[list[Instr], OptimizationReport]:
        code = [Instr(i.op, i.args, i.line, list(i.source_lines)) for i in code]
        self.report.instrucciones_antes = len(code)
        changed = True
        while changed:
            changed = False
            for pass_ in (self._dead_conditionals, self._merge_funds, self._redundant_queries):
                new_code = pass_(code)
                if new_code is not None:
                    code, changed = new_code, True
        self.report.instrucciones_despues = len(code)
        return code, self.report

    def _log(self, name, desc, just, removed: list[Instr], added: list[Instr]) -> None:
        lines = sorted({ln for ins in removed for ln in ins.source_lines})
        self.report.entries.append(
            OptimizationEntry(name, desc, just, lines, [i.text() for i in removed], [i.text() for i in added])
        )

    # ------------------------------------------------------------- pase 1
    def _dead_conditionals(self, code: list[Instr]) -> list[Instr] | None:
        for i in range(len(code) - 2):
            load, cmp_, jump = code[i], code[i + 1], code[i + 2]
            if not (
                load.op == Op.LOAD_BAL
                and cmp_.op == Op.COMPARE and cmp_.args[1] == load.args[0]
                and jump.op == Op.JUMP_IF_FALSE and jump.args[0] == cmp_.args[0]
            ):
                continue
            acc = self.symbols.lookup(load.args[1])
            if acc is None:
                continue
            label = jump.args[1]
            end = next(
                (k for k in range(i + 3, len(code)) if code[k].op == Op.LABEL and code[k].args[0] == label),
                None,
            )
            if end is None:
                continue
            lower = -acc.limite_sobregiro
            _, _, op, value = cmp_.args
            verdict = _decide(op, value, lower)
            if verdict is None:
                continue
            cond = f"{acc.identificador} {op} {format_amount(value)}"
            invariant = (
                f"El saldo de '{acc.identificador}' nunca baja de {format_amount(lower)} "
                f"(límite de sobregiro {format_amount(acc.limite_sobregiro)}, garantizado por "
                f"la restricción chk_saldo_sobregiro)"
            )
            if verdict is False:
                removed = code[i : end + 1]
                self._log(
                    "Eliminación de código muerto",
                    f"Se eliminó el bloque de 'SI {cond}': la condición siempre es falsa.",
                    f"{invariant}, así que '{cond}' nunca se cumple y el cuerpo es inalcanzable. "
                    "Eliminarlo no cambia ningún efecto observable.",
                    removed, [],
                )
                return code[:i] + code[end + 1 :]
            body = code[i + 3 : end]
            self._log(
                "Eliminación de código muerto",
                f"Se eliminó la comprobación de 'SI {cond}': la condición siempre es verdadera.",
                f"{invariant}, así que '{cond}' siempre se cumple. El salto nunca se toma; "
                "se conserva solo el cuerpo.",
                [load, cmp_, jump, code[end]], [],
            )
            return code[:i] + body + code[end + 1 :]
        return None

    # ------------------------------------------------------------- pase 2
    def _merge_funds(self, code: list[Instr]) -> list[Instr] | None:
        for i in range(len(code)):
            for kind, matcher, size in (("DEPOSITO", _match_deposit, 3), ("RETIRO", _match_withdraw, 4)):
                first = matcher(code, i)
                if first is None:
                    continue
                acc, total = first
                j = i + size
                while (nxt := matcher(code, j)) is not None and nxt[0] == acc:
                    total += nxt[1]
                    j += size
                if j == i + size:
                    continue  # un solo grupo, nada que fusionar
                removed = code[i:j]
                lines = sorted({ln for ins in removed for ln in ins.source_lines})
                ln = removed[0].line
                if kind == "DEPOSITO":
                    merged = [
                        Instr(Op.CHECK_ACTIVE, (acc,), ln, lines),
                        Instr(Op.ADD_FUNDS, (acc, total), ln, lines),
                        Instr(Op.LOG_TX, ("DEPOSITO", None, acc, total), ln, lines),
                    ]
                    just = (
                        "La suma es asociativa y no hay lecturas del saldo entre los depósitos, "
                        "así que el saldo final es idéntico. El log registra un solo movimiento neto."
                    )
                else:
                    merged = [
                        Instr(Op.CHECK_ACTIVE, (acc,), ln, lines),
                        Instr(Op.CHECK_BALANCE, (acc, total), ln, lines),
                        Instr(Op.SUB_FUNDS, (acc, total), ln, lines),
                        Instr(Op.LOG_TX, ("RETIRO", acc, None, total), ln, lines),
                    ]
                    just = (
                        "Como todos los montos son > 0, CHECK_BALANCE del total falla si y solo si "
                        "fallaría alguno de los retiros originales; ante un fallo se revierte todo el "
                        "programa, así que el resultado observable es el mismo. El log registra un "
                        "solo movimiento neto."
                    )
                n = (j - i) // size
                self._log(
                    "Fusión de fondos",
                    f"Se fusionaron {n} {'depósitos' if kind == 'DEPOSITO' else 'retiros'} consecutivos "
                    f"sobre '{acc}' en uno de {format_amount(total)}.",
                    just, removed, merged,
                )
                return code[:i] + merged + code[j:]
        return None

    # ------------------------------------------------------------- pase 3
    def _redundant_queries(self, code: list[Instr]) -> list[Instr] | None:
        for i, ins in enumerate(code):
            if ins.op not in (Op.QUERY_ACCOUNT, Op.LIST_ACCOUNTS):
                continue
            for j in range(i + 1, len(code)):
                other = code[j]
                if other.op in CONTROL_FLOW:
                    break
                if other.op in WRITES_ACCOUNT and (
                    ins.op == Op.LIST_ACCOUNTS or other.args[0] == ins.args[0]
                ):
                    break
                if other.op == ins.op and other.args == ins.args:
                    what = (
                        f"CONSULTAR {ins.args[0]}" if ins.op == Op.QUERY_ACCOUNT else "LISTAR CUENTAS"
                    )
                    self._log(
                        "Eliminación de código muerto",
                        f"Se eliminó un '{what}' repetido.",
                        "Entre ambas consultas no hay escrituras sobre los datos consultados ni "
                        "saltos, así que la segunda devolvería exactamente lo mismo que la primera. "
                        "Las consultas no tienen efectos sobre la base de datos.",
                        [other], [],
                    )
                    return code[:j] + code[j + 1 :]
        return None


def optimize(code: list[Instr], symbols: SymbolTable) -> tuple[list[Instr], OptimizationReport]:
    return Optimizer(symbols).optimize(code)
