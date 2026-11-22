"""Pruebas de integración contra PostgreSQL real.

Se ejecutan solo si TEST_DATABASE_URL está definida. ¡Vacían las tablas!
Dentro de Docker:

    docker compose exec -e TEST_DATABASE_URL=$DATABASE_URL backend pytest -q tests/test_postgres.py

(o usa una base de datos aparte para no perder los datos de la demo).
"""
import os
import threading

import pytest

from app.compiler.pipeline import compile_source
from app.db.seed import seed_accounts
from app.services.mailer import FakeMailer
from app.vm.machine import VirtualMachine

from .conftest import balances, requires_postgres

pytestmark = requires_postgres


@pytest.fixture
def pg():
    from app.db.repository import PostgresRepository

    repo = PostgresRepository(os.environ["TEST_DATABASE_URL"], max_size=5)
    repo.open()
    with repo.pool.connection() as conn:
        conn.execute("TRUNCATE transacciones, notificaciones, ejecuciones, cuentas RESTART IDENTITY CASCADE")
        for a in seed_accounts():
            conn.execute(
                """INSERT INTO cuentas (identificador, titular, tipo, saldo, estado,
                   limite_sobregiro, operaciones_permitidas)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (a.identificador, a.titular, a.tipo, a.saldo, a.estado,
                 a.limite_sobregiro, a.operaciones_permitidas),
            )
    yield repo
    repo.close()


def _run(repo, src, mailer=None):
    result = compile_source(src, repo.load_symbol_table())
    assert result.success, [str(e) for e in result.errors]
    return VirtualMachine(repo, mailer or FakeMailer()).run(result.ir_optimized, src)


def test_symbol_table_desde_postgres(pg):
    st = pg.load_symbol_table()
    assert st.names() == ["cuenta1", "cuenta2", "cuenta3", "cuenta4"]
    c3 = st.lookup("cuenta3")
    assert c3.tipo == "INVERSION" and c3.operaciones_permitidas == ["DEPOSITAR", "TRANSFERIR_DESTINO"]


def test_commit_en_postgres(pg):
    res = _run(pg, 'TRANSFERIR cuenta1 A cuenta2 100\nNOTIFICAR "ok"\nBLOQUEAR cuenta2')
    assert res.status == "OK", res.error
    b = balances(pg)
    assert (b["cuenta1"], b["cuenta2"]) == (4900, 2600)
    assert [t["tipo"] for t in pg.list_transactions()] == ["BLOQUEO", "TRANSFERENCIA"]
    assert pg.list_notifications()[0]["estado_envio"] == "ENVIADO"
    ex = pg.list_executions()[0]
    assert ex["estado"] == "OK" and ex["traza"][-1]["instr"] == "COMMIT"


def test_rollback_en_postgres(pg):
    res = _run(pg, 'DEPOSITAR cuenta2 100\nNOTIFICAR "x"\nSI cuenta1 > 1 ENTONCES RETIRAR cuenta1 99999')
    assert res.status == "ERROR"
    assert balances(pg)["cuenta2"] == 2500
    assert pg.list_transactions() == [] and pg.list_notifications() == []
    (ex,) = pg.list_executions()
    assert ex["estado"] == "ERROR" and ex["traza"][-1]["status"] == "rollback"


def test_check_constraint_de_postgres(pg):
    from decimal import Decimal

    from app.compiler.ir import Instr, Op

    code = [Instr(Op.SUB_FUNDS, ("cuenta1", Decimal("99999")), 1), Instr(Op.HALT)]
    res = VirtualMachine(pg, FakeMailer()).run(code, "?")
    assert res.status == "ERROR" and "chk_saldo_sobregiro" in res.error["message"]


def test_concurrencia_sin_perder_actualizaciones(pg):
    """20 depósitos concurrentes de 1 sobre la misma cuenta: FOR UPDATE los serializa."""
    errors = []

    def worker():
        try:
            assert _run(pg, "DEPOSITAR cuenta1 1\nTRANSFERIR cuenta2 A cuenta1 1").status == "OK"
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    b = balances(pg)
    assert b["cuenta1"] == 5040 and b["cuenta2"] == 2480


def test_transferencias_cruzadas_no_producen_deadlock(pg):
    errors = []

    def a_to_b():
        try:
            for _ in range(10):
                _run(pg, "TRANSFERIR cuenta1 A cuenta2 1")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def b_to_a():
        try:
            for _ in range(10):
                _run(pg, "TRANSFERIR cuenta2 A cuenta1 1")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=f) for f in (a_to_b, b_to_a, a_to_b, b_to_a)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    b = balances(pg)
    assert (b["cuenta1"], b["cuenta2"]) == (5000, 2500)
