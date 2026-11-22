from decimal import Decimal

from app.compiler.ir import Instr, Op
from app.services.mailer import FakeMailer
from app.vm.machine import VirtualMachine, involved_accounts

from .conftest import balances, states


def test_deposito_actualiza_saldo_y_log(run, repo):
    res = run("DEPOSITAR cuenta1 500")
    assert res.status == "OK"
    assert balances(repo)["cuenta1"] == 5500
    (tx,) = repo.list_transactions()
    assert tx["tipo"] == "DEPOSITO" and tx["cuenta_destino"] == "cuenta1"
    assert tx["monto"] == 500 and tx["saldo_destino"] == 5500
    assert tx["ejecucion_id"] == res.ejecucion_id


def test_transferencia(run, repo):
    run("TRANSFERIR cuenta1 A cuenta2 100")
    b = balances(repo)
    assert (b["cuenta1"], b["cuenta2"]) == (4900, 2600)
    (tx,) = repo.list_transactions()
    assert (tx["saldo_origen"], tx["saldo_destino"]) == (4900, 2600)


def test_condicion_verdadera_ejecuta_cuerpo(run, repo):
    res = run('SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto"')
    assert [e["mensaje"] for e in res.effects] == ["Saldo alto"]
    assert any(t["status"] == "ok" and "verdadero" in t["detail"] for t in res.trace)


def test_condicion_falsa_salta(run, repo):
    res = run('SI cuenta1 > 999999 ENTONCES NOTIFICAR "x"')
    assert res.effects == []
    assert any(t["status"] == "jump" for t in res.trace)


def test_fondos_insuficientes_en_ejecucion_hace_rollback_total(run, repo, mailer):
    # La semántica no puede rechazarlo: el retiro está dentro de un SI
    src = (
        "DEPOSITAR cuenta2 100\n"
        'NOTIFICAR "antes"\n'
        'ENVIAR CORREO A "a@b.com" MENSAJE "no debe salir"\n'
        "SI cuenta1 > 10 ENTONCES RETIRAR cuenta1 9999"
    )
    res = run(src)
    assert res.status == "ERROR"
    assert "fondos insuficientes" in res.error["message"] and res.error["line"] == 4
    assert balances(repo)["cuenta2"] == 2500  # el depósito previo se revirtió
    assert repo.list_transactions() == []
    assert repo.list_notifications() == []
    assert mailer.sent == []
    assert res.trace[-2]["status"] == "trap" and res.trace[-1]["status"] == "rollback"


def test_ejecucion_fallida_queda_registrada(run, repo):
    res = run("SI cuenta1 > 10 ENTONCES RETIRAR cuenta1 9999")
    (ex,) = repo.list_executions()
    assert ex["id"] == res.ejecucion_id and ex["estado"] == "ERROR"
    assert "fondos insuficientes" in ex["error"]
    assert ex["traza"]


def test_ejecucion_exitosa_queda_registrada(run, repo):
    res = run("LISTAR CUENTAS")
    (ex,) = repo.list_executions()
    assert ex["estado"] == "OK" and ex["traza"][-1]["instr"] == "COMMIT"


def test_check_active_revalida_en_ejecucion(run, repo):
    # Bloqueada solo si se cumple la condición: la semántica lo deja pasar
    res = run("SI cuenta1 > 10 ENTONCES BLOQUEAR cuenta1\nDEPOSITAR cuenta1 5")
    assert res.status == "ERROR" and "BLOQUEADA" in res.error["message"]
    assert states(repo)["cuenta1"] == "ACTIVA"


def test_bloquear_y_activar_persisten(run, repo):
    run("BLOQUEAR cuenta1\nACTIVAR cuenta4")
    s = states(repo)
    assert (s["cuenta1"], s["cuenta4"]) == ("BLOQUEADA", "ACTIVA")
    assert [t["tipo"] for t in reversed(repo.list_transactions())] == ["BLOQUEO", "ACTIVACION"]


def test_sobregiro_de_cuenta_corriente(run, repo):
    assert run("RETIRAR cuenta2 3500").status == "OK"
    assert balances(repo)["cuenta2"] == -1000


def test_efectos_se_entregan_tras_commit_en_orden(run, repo, mailer):
    res = run('NOTIFICAR "uno"\nENVIAR CORREO A "ana@x.com" MENSAJE "dos"\nNOTIFICAR "tres"')
    assert [e["mensaje"] for e in res.effects] == ["uno", "dos", "tres"]
    assert all(e["estado_envio"] == "ENVIADO" for e in res.effects)
    assert mailer.sent == [("ana@x.com", "dos")]
    stored = list(reversed(repo.list_notifications()))
    assert [(n["canal"], n["estado_envio"]) for n in stored] == [
        ("PANEL", "ENVIADO"), ("EMAIL", "ENVIADO"), ("PANEL", "ENVIADO")
    ]


def test_fallo_smtp_no_revierte_la_transaccion(repo):
    from app.compiler.pipeline import compile_source

    src = 'DEPOSITAR cuenta1 1\nENVIAR CORREO A "ana@x.com" MENSAJE "hola"'
    result = compile_source(src, repo.load_symbol_table())
    res = VirtualMachine(repo, FakeMailer(fail=True)).run(result.ir_optimized, src)
    assert res.status == "OK"
    assert balances(repo)["cuenta1"] == 5001
    (email,) = res.effects
    assert email["estado_envio"] == "FALLIDO" and email["error"]
    assert repo.list_notifications()[0]["estado_envio"] == "FALLIDO"


def test_consultar_y_listar_reflejan_cambios_del_programa(run):
    res = run("DEPOSITAR cuenta1 1\nCONSULTAR cuenta1\nLISTAR CUENTAS")
    query = next(t for t in res.trace if "account" in t)
    listing = next(t for t in res.trace if "accounts" in t)
    assert query["account"]["saldo"] == 5001
    assert {a["identificador"]: a["saldo"] for a in listing["accounts"]}["cuenta1"] == 5001
    assert len(listing["accounts"]) == 4


def test_vm_usa_datos_reales_y_no_el_snapshot(repo, mailer):
    """Si el saldo cambió entre compilar y ejecutar, CHECK_BALANCE lo detecta."""
    from app.compiler.pipeline import compile_source

    src = "RETIRAR cuenta1 4000"
    compiled = compile_source(src, repo.load_symbol_table())  # snapshot: 5000
    assert compiled.success
    # Otro programa retira 2000 antes de que este se ejecute
    other = compile_source("RETIRAR cuenta1 2000", repo.load_symbol_table())
    VirtualMachine(repo, mailer).run(other.ir_optimized, "otro")
    res = VirtualMachine(repo, mailer).run(compiled.ir_optimized, src)
    assert res.status == "ERROR"
    assert balances(repo)["cuenta1"] == 3000


def test_cuenta_inexistente_en_ejecucion(repo, mailer):
    code = [Instr(Op.CHECK_ACTIVE, ("fantasma",), 1), Instr(Op.HALT)]
    res = VirtualMachine(repo, mailer).run(code, "?")
    assert res.status == "ERROR" and "no existe" in res.error["message"]


def test_restriccion_de_bd_es_ultima_barrera(repo, mailer):
    # IR construido a mano sin CHECK_BALANCE: la restricción del repositorio lo frena
    code = [Instr(Op.SUB_FUNDS, ("cuenta1", Decimal("99999")), 1), Instr(Op.HALT)]
    res = VirtualMachine(repo, mailer).run(code, "?")
    assert res.status == "ERROR" and "chk_saldo_sobregiro" in res.error["message"]
    assert balances(repo)["cuenta1"] == 5000


def test_involved_accounts_ordenadas(compile_ok):
    code = compile_ok("TRANSFERIR cuenta2 A cuenta1 1\nSI cuenta3 > 1 ENTONCES CONSULTAR cuenta4").ir
    assert involved_accounts(code) == ["cuenta1", "cuenta2", "cuenta3", "cuenta4"]


def test_traza_incluye_linea_fuente(run):
    res = run("LISTAR CUENTAS\nDEPOSITAR cuenta1 5")
    lines = [t["line"] for t in res.trace if t["pc"] is not None and t["instr"] != "HALT"]
    assert lines == [1, 2, 2, 2]
