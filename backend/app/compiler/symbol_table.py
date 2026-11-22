"""Tabla de símbolos: reflejo en memoria de la tabla `cuentas`.

Se carga como snapshot al compilar. El analizador semántico trabaja sobre una
copia para simular los cambios de saldo y estado que hace el propio programa.
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from decimal import Decimal

OPERACIONES = ("DEPOSITAR", "RETIRAR", "TRANSFERIR_ORIGEN", "TRANSFERIR_DESTINO")


@dataclass
class AccountSymbol:
    identificador: str
    titular: str
    tipo: str  # AHORRO | CORRIENTE | INVERSION
    saldo: Decimal
    estado: str  # ACTIVA | BLOQUEADA
    limite_sobregiro: Decimal = Decimal("0")
    operaciones_permitidas: list[str] = field(default_factory=lambda: list(OPERACIONES))

    def __post_init__(self) -> None:
        self.saldo = Decimal(str(self.saldo))
        self.limite_sobregiro = Decimal(str(self.limite_sobregiro))
        self.operaciones_permitidas = list(self.operaciones_permitidas)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["saldo"] = float(self.saldo)
        data["limite_sobregiro"] = float(self.limite_sobregiro)
        return data


class SymbolTable:
    def __init__(self, accounts: list[AccountSymbol] | None = None):
        self._symbols: dict[str, AccountSymbol] = {}
        for acc in accounts or []:
            self._symbols[acc.identificador] = acc

    def lookup(self, name: str) -> AccountSymbol | None:
        return self._symbols.get(name)

    def __contains__(self, name: str) -> bool:
        return name in self._symbols

    def names(self) -> list[str]:
        return sorted(self._symbols)

    def accounts(self) -> list[AccountSymbol]:
        return [self._symbols[n] for n in self.names()]

    def copy(self) -> "SymbolTable":
        return SymbolTable([copy.deepcopy(a) for a in self._symbols.values()])

    def to_list(self) -> list[dict]:
        return [a.to_dict() for a in self.accounts()]
