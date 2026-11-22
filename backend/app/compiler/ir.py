"""Representación intermedia: código de tres direcciones (TAC) para la VM."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class Op(str, Enum):
    CHECK_ACTIVE = "CHECK_ACTIVE"
    CHECK_BALANCE = "CHECK_BALANCE"
    SUB_FUNDS = "SUB_FUNDS"
    ADD_FUNDS = "ADD_FUNDS"
    LOAD_BAL = "LOAD_BAL"
    COMPARE = "COMPARE"
    JUMP_IF_FALSE = "JUMP_IF_FALSE"
    LABEL = "LABEL"
    QUERY_ACCOUNT = "QUERY_ACCOUNT"
    LIST_ACCOUNTS = "LIST_ACCOUNTS"
    SET_STATE = "SET_STATE"
    LOG_TX = "LOG_TX"
    NOTIFY = "NOTIFY"
    SEND_EMAIL = "SEND_EMAIL"
    HALT = "HALT"


# Instrucciones que modifican la cuenta indicada en args[0]
WRITES_ACCOUNT = {Op.ADD_FUNDS, Op.SUB_FUNDS, Op.SET_STATE}
# Instrucciones que rompen un bloque básico
CONTROL_FLOW = {Op.LABEL, Op.JUMP_IF_FALSE, Op.HALT}


def format_amount(value: Decimal) -> str:
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


@dataclass
class Instr:
    op: Op
    args: tuple = ()
    line: int | None = None  # línea del código fuente que la originó
    source_lines: list[int] = field(default_factory=list)  # varias si fue fusionada

    def __post_init__(self) -> None:
        if not self.source_lines and self.line is not None:
            self.source_lines = [self.line]

    def _fmt_arg(self, arg) -> str:
        if arg is None:
            return "_"
        if isinstance(arg, Decimal):
            return format_amount(arg)
        if self.op in (Op.NOTIFY, Op.SEND_EMAIL):
            return f'"{arg}"'
        return str(arg)

    def text(self) -> str:
        if not self.args:
            return self.op.value
        return f"{self.op.value:<14}{', '.join(self._fmt_arg(a) for a in self.args)}"

    def to_dict(self) -> dict:
        return {
            "op": self.op.value,
            "args": [str(a) if isinstance(a, Decimal) else a for a in self.args],
            "line": self.line,
            "source_lines": self.source_lines,
            "text": self.text(),
        }

    def __str__(self) -> str:
        return self.text()


def ir_to_text(code: list[Instr]) -> str:
    return "\n".join(i.text() for i in code)
