"""Nodos del árbol de sintaxis abstracta (AST).

Cada nodo conoce su posición en el código fuente y sabe serializarse a JSON con
`to_dict()`, que es lo que la API envía al visor del frontend.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from decimal import Decimal


def _serialize(value):
    if isinstance(value, Node):
        return value.to_dict()
    if isinstance(value, list):
        return [_serialize(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    return value


@dataclass(kw_only=True)
class Node:
    line: int
    column: int

    def to_dict(self) -> dict:
        data = {"type": type(self).__name__}
        for f in fields(self):
            data[f.name] = _serialize(getattr(self, f.name))
        return data


# --------------------------------------------------------------- hojas
@dataclass(kw_only=True)
class Identificador(Node):
    name: str


@dataclass(kw_only=True)
class Numero(Node):
    value: Decimal


@dataclass(kw_only=True)
class Cadena(Node):
    value: str


# ---------------------------------------------------------- sentencias
@dataclass(kw_only=True)
class Sentencia(Node):
    pass


@dataclass(kw_only=True)
class Depositar(Sentencia):
    cuenta: Identificador
    monto: Numero


@dataclass(kw_only=True)
class Retirar(Sentencia):
    cuenta: Identificador
    monto: Numero


@dataclass(kw_only=True)
class Transferir(Sentencia):
    origen: Identificador
    destino: Identificador
    monto: Numero


@dataclass(kw_only=True)
class Consultar(Sentencia):
    cuenta: Identificador


@dataclass(kw_only=True)
class ListarCuentas(Sentencia):
    pass


@dataclass(kw_only=True)
class Bloquear(Sentencia):
    cuenta: Identificador


@dataclass(kw_only=True)
class Activar(Sentencia):
    cuenta: Identificador


@dataclass(kw_only=True)
class Notificar(Sentencia):
    mensaje: Cadena


@dataclass(kw_only=True)
class EnviarCorreo(Sentencia):
    destinatario: Cadena
    mensaje: Cadena


@dataclass(kw_only=True)
class Condicional(Sentencia):
    cuenta: Identificador
    operador: str
    valor: Numero
    cuerpo: Sentencia


@dataclass(kw_only=True)
class Programa(Node):
    sentencias: list[Sentencia] = field(default_factory=list)
