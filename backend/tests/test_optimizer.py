import pytest

from app.db.repository import InMemoryRepository
from app.db.seed import seed_accounts
from app.services.mailer import FakeMailer
from app.compiler.pipeline import compile_source
from app.compiler.symbol_table import SymbolTable
from app.vm.machine import VirtualMachine


def opt(compile_ok, src):
    r = compile_ok(src)
    return [i.text() for i in r.ir_optimized], r.report


def test_fusion_de_depositos(compile_ok):
    code, report = opt(compile_ok, "DEPOSITAR cuenta1 100\nDEPOSITAR cuenta1 50\nDEPOSITAR cuenta1 25")
    assert code == [
        "CHECK_ACTIVE  cuenta1",
        "ADD_FUNDS     cuenta1, 175",
        "LOG_TX        DEPOSITO, _, cuenta1, 175",
        "HALT",
    ]
    (entry,) = report.entries
    assert entry.optimizacion == "Fusión de fondos"
    assert entry.lineas == [1, 2, 3]
    assert entry.justificacion


def test_fusion_de_retiros(compile_ok):
    code, _ = opt(compile_ok, "RETIRAR cuenta1 100\nRETIRAR cuenta1 0.5")
    assert code == [
        "CHECK_ACTIVE  cuenta1",
        "CHECK_BALANCE cuenta1, 100.5",
        "SUB_FUNDS     cuenta1, 100.5",
        "LOG_TX        RETIRO, cuenta1, _, 100.5",
        "HALT",
    ]


def test_no_fusiona_cuentas_distintas(compile_ok):
    code, report = opt(compile_ok, "DEPOSITAR cuenta1 1\nDEPOSITAR cuenta2 1")
    assert report.entries == []


def test_no_fusiona_deposito_con_retiro(compile_ok):
    _, report = opt(compile_ok, "DEPOSITAR cuenta1 1\nRETIRAR cuenta1 1")
    assert report.entries == []


@pytest.mark.parametrize(
    "middle",
    ["CONSULTAR cuenta1", 'NOTIFICAR "x"', 'ENVIAR CORREO A "a@b.com" MENSAJE "x"',
     "SI cuenta2 > 5 ENTONCES LISTAR CUENTAS"],
)
def test_no_fusiona_a_traves_de_barreras(compile_ok, middle):
    _, report = opt(compile_ok, f"DEPOSITAR cuenta1 1\n{middle}\nDEPOSITAR cuenta1 1")
    assert not [e for e in report.entries if e.optimizacion == "Fusión de fondos"]


def test_no_fusiona_cuerpo_de_si_con_sentencia_siguiente(compile_ok):
    _, report = opt(compile_ok, "SI cuenta1 > 5 ENTONCES DEPOSITAR cuenta1 1\nDEPOSITAR cuenta1 1")
    assert report.entries == []


def test_dce_condicion_siempre_falsa(compile_ok):
    code, report = opt(compile_ok, 'SI cuenta1 < 0 ENTONCES NOTIFICAR "imposible"\nLISTAR CUENTAS')
    assert code == ["LIST_ACCOUNTS", "HALT"]
    assert "siempre es falsa" in report.entries[0].descripcion
    assert "chk_saldo_sobregiro" in report.entries[0].justificacion


def test_dce_condicion_siempre_verdadera(compile_ok):
    code, report = opt(compile_ok, 'SI cuenta1 >= 0 ENTONCES NOTIFICAR "siempre"')
    assert code == ['NOTIFY        "siempre"', "HALT"]
    assert "siempre es verdadera" in report.entries[0].descripcion


def test_dce_no_aplica_con_sobregiro(compile_ok):
    # cuenta2 es CORRIENTE con sobregiro 1000: su saldo sí puede ser negativo
    _, report = opt(compile_ok, 'SI cuenta2 < 0 ENTONCES NOTIFICAR "negativo"')
    assert report.entries == []


def test_dce_no_usa_el_saldo_del_snapshot(compile_ok):
    # cuenta1 tiene 5000 en el snapshot, pero eso puede cambiar antes de ejecutar
    _, report = opt(compile_ok, 'SI cuenta1 > 100 ENTONCES NOTIFICAR "x"')
    assert report.entries == []


def test_dce_expone_fusion(compile_ok):
    code, report = opt(compile_ok, "DEPOSITAR cuenta1 1\nSI cuenta1 >= 0 ENTONCES DEPOSITAR cuenta1 2")
    assert "ADD_FUNDS     cuenta1, 3" in code
    assert [e.optimizacion for e in report.entries] == ["Eliminación de código muerto", "Fusión de fondos"]


def test_consulta_repetida(compile_ok):
    code, _ = opt(compile_ok, "CONSULTAR cuenta1\nCONSULTAR cuenta1\nLISTAR CUENTAS\nLISTAR CUENTAS")
    assert code == ["QUERY_ACCOUNT cuenta1", "LIST_ACCOUNTS", "HALT"]


def test_consulta_repetida_con_escritura_de_otra_cuenta_en_medio(compile_ok):
    code, _ = opt(compile_ok, "CONSULTAR cuenta1\nDEPOSITAR cuenta2 5\nCONSULTAR cuenta1")
    assert code.count("QUERY_ACCOUNT cuenta1") == 1


def test_consulta_no_se_elimina_si_la_cuenta_cambio(compile_ok):
    code, _ = opt(compile_ok, "CONSULTAR cuenta1\nDEPOSITAR cuenta1 5\nCONSULTAR cuenta1")
    assert code.count("QUERY_ACCOUNT cuenta1") == 2


def test_listar_no_se_elimina_si_cambio_cualquier_cuenta(compile_ok):
    code, _ = opt(compile_ok, "LISTAR CUENTAS\nDEPOSITAR cuenta2 5\nLISTAR CUENTAS")
    assert code.count("LIST_ACCOUNTS") == 2


def test_notificaciones_nunca_se_eliminan_ni_reordenan(compile_ok):
    code, _ = opt(compile_ok, 'NOTIFICAR "a"\nNOTIFICAR "a"\nDEPOSITAR cuenta1 1\nNOTIFICAR "b"')
    notifies = [c for c in code if c.startswith("NOTIFY")]
    assert notifies == ['NOTIFY        "a"', 'NOTIFY        "a"', 'NOTIFY        "b"']


def test_reporte_cuenta_instrucciones(compile_ok):
    r = compile_ok("DEPOSITAR cuenta1 1\nDEPOSITAR cuenta1 1")
    d = r.report.to_dict()
    assert d["instrucciones_antes"] == 7 and d["instrucciones_despues"] == 4 and d["eliminadas"] == 3


def test_optimizador_no_modifica_ir_original(compile_ok):
    r = compile_ok("DEPOSITAR cuenta1 1\nDEPOSITAR cuenta1 1")
    assert len(r.ir) == 7


# ------------------------------------------------- equivalencia observable
EQUIVALENCE_PROGRAMS = [
    "DEPOSITAR cuenta1 100\nDEPOSITAR cuenta1 200\nRETIRAR cuenta2 50\nRETIRAR cuenta2 25",
    "RETIRAR cuenta1 2000\nRETIRAR cuenta1 2000\nNOTIFICAR \"ok\"",
    # Falla en ejecución dentro de un SI: debe revertir igual con y sin optimizar
    'DEPOSITAR cuenta1 10\nDEPOSITAR cuenta1 10\nSI cuenta1 > 1 ENTONCES RETIRAR cuenta1 99999\nNOTIFICAR "x"',
    'SI cuenta1 < 0 ENTONCES ENVIAR CORREO A "a@b.com" MENSAJE "nunca"\nNOTIFICAR "fin"',
    'SI cuenta1 >= 0 ENTONCES ENVIAR CORREO A "a@b.com" MENSAJE "siempre"',
    "CONSULTAR cuenta1\nCONSULTAR cuenta1\nTRANSFERIR cuenta1 A cuenta3 300\nLISTAR CUENTAS\nLISTAR CUENTAS",
    "BLOQUEAR cuenta2\nACTIVAR cuenta2\nDEPOSITAR cuenta2 1\nDEPOSITAR cuenta2 1",
    "ACTIVAR cuenta4\nRETIRAR cuenta4 100\nRETIRAR cuenta4 100\nBLOQUEAR cuenta4",
    # Sobregiro de corriente: el retiro fusionado cae justo en el límite
    "RETIRAR cuenta2 3000\nRETIRAR cuenta2 500",
    'SI cuenta2 > 2000 ENTONCES RETIRAR cuenta2 3600\nNOTIFICAR "despues"',
]


def _observe(src, optimize):
    repo = InMemoryRepository(seed_accounts())
    mailer = FakeMailer()
    result = compile_source(src, SymbolTable(seed_accounts()))
    assert result.success, [str(e) for e in result.errors]
    exe = VirtualMachine(repo, mailer).run(result.ir_optimized if optimize else result.ir, src)
    accounts = {a["identificador"]: (a["saldo"], a["estado"]) for a in repo.list_accounts()}
    panel = [n["mensaje"] for n in reversed(repo.list_notifications()) if n["canal"] == "PANEL"]
    return exe.status, accounts, panel, mailer.sent


@pytest.mark.parametrize("src", EQUIVALENCE_PROGRAMS)
def test_programa_optimizado_es_equivalente(src):
    assert _observe(src, optimize=True) == _observe(src, optimize=False)


def test_la_bateria_incluye_programas_que_fallan():
    statuses = {_observe(src, True)[0] for src in EQUIVALENCE_PROGRAMS}
    assert statuses == {"OK", "ERROR"}
