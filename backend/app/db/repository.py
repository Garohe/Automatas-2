"""Repositorios de datos.

`Repository` define la interfaz que usa la VM y la API. Hay dos
implementaciones con el mismo comportamiento observable:

* `PostgresRepository`: la real (psycopg 3 + pool). Bloquea filas con
  `SELECT ... FOR UPDATE` en orden alfabético para evitar deadlocks.
* `InMemoryRepository`: para pruebas y para correr el backend sin base de
  datos. Imita las restricciones CHECK relevantes y la atomicidad: los cambios
  se aplican sobre una copia que solo se confirma si el bloque termina bien.
"""
from __future__ import annotations

import copy
import threading
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Iterator
from uuid import UUID

from ..compiler.symbol_table import AccountSymbol, SymbolTable


class RepositoryError(Exception):
    """Error de integridad o de acceso a datos."""


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


def _row(d: dict) -> dict:
    return {k: _jsonable(v) for k, v in d.items()}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ====================================================================== interfaz
class UnitOfWork(ABC):
    """Operaciones disponibles DENTRO de una transacción."""

    @abstractmethod
    def lock_accounts(self, ids: list[str]) -> dict[str, AccountSymbol]:
        """Lee y bloquea las cuentas indicadas, en orden alfabético."""

    @abstractmethod
    def all_accounts(self) -> list[AccountSymbol]:
        ...

    @abstractmethod
    def update_account(self, acc: AccountSymbol) -> None:
        ...

    @abstractmethod
    def insert_execution(self, ejecucion_id: str, source: str, estado: str) -> None:
        ...

    @abstractmethod
    def finish_execution(self, ejecucion_id: str, traza: list, estado: str = "OK", error: str | None = None) -> None:
        ...

    @abstractmethod
    def insert_transaction(
        self, ejecucion_id: str, tipo: str, origen: str | None, destino: str | None,
        monto: Decimal | None, saldo_origen: Decimal | None, saldo_destino: Decimal | None,
    ) -> int:
        ...

    @abstractmethod
    def insert_notification(self, ejecucion_id: str, canal: str, destinatario: str | None, mensaje: str) -> int:
        ...


class Repository(ABC):
    @abstractmethod
    def transaction(self) -> Iterator[UnitOfWork]:
        """Context manager: COMMIT si el bloque termina bien, ROLLBACK si lanza."""

    @abstractmethod
    def load_symbol_table(self) -> SymbolTable:
        ...

    def list_accounts(self) -> list[dict]:
        return self.load_symbol_table().to_list()

    @abstractmethod
    def record_failed_execution(self, ejecucion_id: str, source: str, traza: list, error: str) -> None:
        ...

    @abstractmethod
    def update_notification_status(self, notification_id: int, estado: str) -> None:
        ...

    @abstractmethod
    def list_transactions(self, limit: int = 100) -> list[dict]:
        ...

    @abstractmethod
    def list_notifications(self, limit: int = 100) -> list[dict]:
        ...

    @abstractmethod
    def list_executions(self, limit: int = 50) -> list[dict]:
        ...

    @abstractmethod
    def ping(self) -> bool:
        ...


# ==================================================================== en memoria
class _MemoryState:
    def __init__(self) -> None:
        self.accounts: dict[str, AccountSymbol] = {}
        self.executions: list[dict] = []
        self.transactions: list[dict] = []
        self.notifications: list[dict] = []
        self.tx_seq = 0
        self.notif_seq = 0


class _MemoryUnitOfWork(UnitOfWork):
    def __init__(self, state: _MemoryState):
        self.s = state

    def lock_accounts(self, ids: list[str]) -> dict[str, AccountSymbol]:
        return {i: copy.deepcopy(self.s.accounts[i]) for i in sorted(set(ids)) if i in self.s.accounts}

    def all_accounts(self) -> list[AccountSymbol]:
        return [copy.deepcopy(self.s.accounts[k]) for k in sorted(self.s.accounts)]

    def update_account(self, acc: AccountSymbol) -> None:
        # Imita el CHECK chk_saldo_sobregiro de PostgreSQL
        if acc.saldo < -acc.limite_sobregiro:
            raise RepositoryError(
                f"violación de chk_saldo_sobregiro en '{acc.identificador}' (saldo {acc.saldo})"
            )
        self.s.accounts[acc.identificador] = copy.deepcopy(acc)

    def insert_execution(self, ejecucion_id: str, source: str, estado: str) -> None:
        self.s.executions.append({
            "id": ejecucion_id, "codigo_fuente": source, "estado": estado,
            "traza": None, "error": None, "creado_en": _now(),
        })

    def finish_execution(self, ejecucion_id, traza, estado="OK", error=None) -> None:
        for ex in self.s.executions:
            if ex["id"] == ejecucion_id:
                ex.update(traza=traza, estado=estado, error=error)

    def insert_transaction(self, ejecucion_id, tipo, origen, destino, monto, saldo_origen, saldo_destino) -> int:
        if monto is not None and monto <= 0:
            raise RepositoryError("violación de CHECK: monto > 0")
        self.s.tx_seq += 1
        self.s.transactions.append({
            "id": self.s.tx_seq, "ejecucion_id": ejecucion_id, "tipo": tipo,
            "cuenta_origen": origen, "cuenta_destino": destino, "monto": monto,
            "saldo_origen": saldo_origen, "saldo_destino": saldo_destino, "creado_en": _now(),
        })
        return self.s.tx_seq

    def insert_notification(self, ejecucion_id, canal, destinatario, mensaje) -> int:
        self.s.notif_seq += 1
        self.s.notifications.append({
            "id": self.s.notif_seq, "ejecucion_id": ejecucion_id, "canal": canal,
            "destinatario": destinatario, "mensaje": mensaje, "estado_envio": "PENDIENTE",
            "creado_en": _now(),
        })
        return self.s.notif_seq


class InMemoryRepository(Repository):
    def __init__(self, accounts: list[AccountSymbol] | None = None):
        self._state = _MemoryState()
        for acc in accounts or []:
            self._state.accounts[acc.identificador] = copy.deepcopy(acc)
        self._lock = threading.RLock()  # serializa transacciones (equivalente a FOR UPDATE)

    @contextmanager
    def transaction(self) -> Iterator[UnitOfWork]:
        with self._lock:
            staging = copy.deepcopy(self._state)
            yield _MemoryUnitOfWork(staging)
            self._state = staging  # COMMIT (si hubo excepción no se llega aquí: ROLLBACK)

    def load_symbol_table(self) -> SymbolTable:
        with self._lock:
            return SymbolTable([copy.deepcopy(a) for a in self._state.accounts.values()])

    def record_failed_execution(self, ejecucion_id, source, traza, error) -> None:
        with self._lock:
            self._state.executions.append({
                "id": ejecucion_id, "codigo_fuente": source, "estado": "ERROR",
                "traza": traza, "error": error, "creado_en": _now(),
            })

    def update_notification_status(self, notification_id: int, estado: str) -> None:
        with self._lock:
            for n in self._state.notifications:
                if n["id"] == notification_id:
                    n["estado_envio"] = estado

    def list_transactions(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [_row(t) for t in reversed(self._state.transactions)][:limit]

    def list_notifications(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [_row(n) for n in reversed(self._state.notifications)][:limit]

    def list_executions(self, limit: int = 50) -> list[dict]:
        with self._lock:
            return [_row(e) for e in reversed(self._state.executions)][:limit]

    def ping(self) -> bool:
        return True


# ==================================================================== PostgreSQL
_ACCOUNT_COLUMNS = (
    "identificador, titular, tipo::text AS tipo, saldo, estado::text AS estado, "
    "limite_sobregiro, operaciones_permitidas"
)


def _account_from_row(row: dict) -> AccountSymbol:
    return AccountSymbol(
        identificador=row["identificador"],
        titular=row["titular"],
        tipo=row["tipo"],
        saldo=row["saldo"],
        estado=row["estado"],
        limite_sobregiro=row["limite_sobregiro"],
        operaciones_permitidas=list(row["operaciones_permitidas"]),
    )


class _PgUnitOfWork(UnitOfWork):
    def __init__(self, conn):
        self.conn = conn

    def lock_accounts(self, ids: list[str]) -> dict[str, AccountSymbol]:
        result: dict[str, AccountSymbol] = {}
        with self.conn.cursor() as cur:
            # Una fila a la vez y en orden alfabético: dos programas concurrentes
            # siempre piden los bloqueos en el mismo orden, así que no hay deadlock.
            for ident in sorted(set(ids)):
                cur.execute(
                    f"SELECT {_ACCOUNT_COLUMNS} FROM cuentas WHERE identificador = %s FOR UPDATE",
                    (ident,),
                )
                row = cur.fetchone()
                if row:
                    result[ident] = _account_from_row(row)
        return result

    def all_accounts(self) -> list[AccountSymbol]:
        with self.conn.cursor() as cur:
            cur.execute(f"SELECT {_ACCOUNT_COLUMNS} FROM cuentas ORDER BY identificador")
            return [_account_from_row(r) for r in cur.fetchall()]

    def update_account(self, acc: AccountSymbol) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE cuentas SET saldo = %s, estado = %s::estado_cuenta WHERE identificador = %s",
                (acc.saldo, acc.estado, acc.identificador),
            )

    def insert_execution(self, ejecucion_id, source, estado) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ejecuciones (id, codigo_fuente, estado) VALUES (%s, %s, %s)",
                (ejecucion_id, source, estado),
            )

    def finish_execution(self, ejecucion_id, traza, estado="OK", error=None) -> None:
        from psycopg.types.json import Jsonb

        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE ejecuciones SET traza = %s, estado = %s, error = %s WHERE id = %s",
                (Jsonb(traza), estado, error, ejecucion_id),
            )

    def insert_transaction(self, ejecucion_id, tipo, origen, destino, monto, saldo_origen, saldo_destino) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO transacciones
                   (ejecucion_id, tipo, cuenta_origen, cuenta_destino, monto, saldo_origen, saldo_destino)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (ejecucion_id, tipo, origen, destino, monto, saldo_origen, saldo_destino),
            )
            return cur.fetchone()["id"]

    def insert_notification(self, ejecucion_id, canal, destinatario, mensaje) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO notificaciones (ejecucion_id, canal, destinatario, mensaje)
                   VALUES (%s, %s, %s, %s) RETURNING id""",
                (ejecucion_id, canal, destinatario, mensaje),
            )
            return cur.fetchone()["id"]


class PostgresRepository(Repository):
    def __init__(self, dsn: str, min_size: int = 1, max_size: int = 10):
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        self.pool = ConnectionPool(
            dsn, min_size=min_size, max_size=max_size,
            kwargs={"row_factory": dict_row}, open=False,
        )

    def open(self) -> None:
        self.pool.open()

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def transaction(self) -> Iterator[UnitOfWork]:
        import psycopg

        try:
            with self.pool.connection() as conn:
                with conn.transaction():
                    yield _PgUnitOfWork(conn)
        except psycopg.Error as exc:
            raise RepositoryError(str(exc).strip()) from exc

    def _query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def _execute(self, sql: str, params: tuple = ()) -> None:
        with self.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(sql, params)

    def load_symbol_table(self) -> SymbolTable:
        rows = self._query(f"SELECT {_ACCOUNT_COLUMNS} FROM cuentas ORDER BY identificador")
        return SymbolTable([_account_from_row(r) for r in rows])

    def record_failed_execution(self, ejecucion_id, source, traza, error) -> None:
        from psycopg.types.json import Jsonb

        self._execute(
            "INSERT INTO ejecuciones (id, codigo_fuente, estado, traza, error) VALUES (%s, %s, 'ERROR', %s, %s)",
            (ejecucion_id, source, Jsonb(traza), error),
        )

    def update_notification_status(self, notification_id: int, estado: str) -> None:
        self._execute("UPDATE notificaciones SET estado_envio = %s WHERE id = %s", (estado, notification_id))

    def list_transactions(self, limit: int = 100) -> list[dict]:
        rows = self._query("SELECT * FROM transacciones ORDER BY id DESC LIMIT %s", (limit,))
        return [_row(r) for r in rows]

    def list_notifications(self, limit: int = 100) -> list[dict]:
        rows = self._query("SELECT * FROM notificaciones ORDER BY id DESC LIMIT %s", (limit,))
        return [_row(r) for r in rows]

    def list_executions(self, limit: int = 50) -> list[dict]:
        rows = self._query(
            "SELECT id, codigo_fuente, estado, error, traza, creado_en FROM ejecuciones "
            "ORDER BY creado_en DESC LIMIT %s",
            (limit,),
        )
        return [_row(r) for r in rows]

    def ping(self) -> bool:
        try:
            self._query("SELECT 1 AS ok")
            return True
        except Exception:
            return False
