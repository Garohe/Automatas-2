"""Cuentas precargadas: las mismas que inserta db/init.sql."""
from __future__ import annotations

from decimal import Decimal

from ..compiler.symbol_table import OPERACIONES, AccountSymbol


def seed_accounts() -> list[AccountSymbol]:
    return [
        AccountSymbol("cuenta1", "Ana López", "AHORRO", Decimal("5000.00"), "ACTIVA", Decimal("0"), list(OPERACIONES)),
        AccountSymbol("cuenta2", "Luis Pérez", "CORRIENTE", Decimal("2500.00"), "ACTIVA", Decimal("1000.00"), list(OPERACIONES)),
        AccountSymbol("cuenta3", "María Gómez", "INVERSION", Decimal("10000.00"), "ACTIVA", Decimal("0"), ["DEPOSITAR", "TRANSFERIR_DESTINO"]),
        AccountSymbol("cuenta4", "Carlos Ruiz", "AHORRO", Decimal("300.00"), "BLOQUEADA", Decimal("0"), list(OPERACIONES)),
    ]
