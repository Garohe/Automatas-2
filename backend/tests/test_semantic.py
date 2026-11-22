import pytest

from app.compiler.pipeline import compile_source


def sem(src, symbols):
    result = compile_source(src, symbols)
    assert result.stage in ("semantico", "completo"), [str(e) for e in result.errors]
    return result


def rules(result):
    return [e.message.split(":")[0] for e in result.errors]


def test_programa_valido(symbols):
    r = sem("DEPOSITAR cuenta1 500\nTRANSFERIR cuenta1 A cuenta2 100\nCONSULTAR cuenta2", symbols)
    assert r.success and not r.warnings


def test_s1_cuenta_inexistente_con_sugerencia(symbols):
    r = sem("DEPOSITAR cuenta9 5", symbols)
    assert rules(r) == ["S1"]
    assert "cuenta9" in r.errors[0].message
    assert (r.errors[0].line, r.errors[0].column) == (1, 11)


def test_s1_en_condicional_y_consulta(symbols):
    r = sem("CONSULTAR zzz\nSI yyy > 5 ENTONCES LISTAR CUENTAS", symbols)
    assert rules(r) == ["S1", "S1"]


def test_s2_monto_cero(symbols):
    assert rules(sem("DEPOSITAR cuenta1 0", symbols)) == ["S2"]


def test_s2_mas_de_dos_decimales(symbols):
    assert rules(sem("DEPOSITAR cuenta1 1.555", symbols)) == ["S2"]


def test_s2_condicional_admite_cero(symbols):
    assert sem("SI cuenta1 > 0 ENTONCES LISTAR CUENTAS", symbols).success


def test_s3_transferencia_a_si_misma(symbols):
    assert rules(sem("TRANSFERIR cuenta1 A cuenta1 5", symbols)) == ["S3"]


def test_s4_inversion_no_permite_retiro(symbols):
    r = sem("RETIRAR cuenta3 10", symbols)
    assert rules(r) == ["S4"] and "INVERSION" in r.errors[0].message


def test_s4_inversion_no_puede_ser_origen(symbols):
    assert rules(sem("TRANSFERIR cuenta3 A cuenta1 10", symbols)) == ["S4"]


def test_s4_inversion_si_puede_ser_destino(symbols):
    assert sem("TRANSFERIR cuenta1 A cuenta3 10", symbols).success


def test_s5_cuenta_bloqueada_rechaza_deposito(symbols):
    assert rules(sem("DEPOSITAR cuenta4 10", symbols)) == ["S5"]


def test_s5_cuenta_bloqueada_como_destino(symbols):
    assert rules(sem("TRANSFERIR cuenta1 A cuenta4 10", symbols)) == ["S5"]


def test_s5_bloqueada_permite_consultar_y_activar(symbols):
    assert sem("CONSULTAR cuenta4\nACTIVAR cuenta4", symbols).success


def test_s5_simula_bloqueo_dentro_del_programa(symbols):
    r = sem("BLOQUEAR cuenta1\nDEPOSITAR cuenta1 5", symbols)
    assert rules(r) == ["S5"] and r.errors[0].line == 2


def test_s5_simula_activacion_dentro_del_programa(symbols):
    assert sem("ACTIVAR cuenta4\nDEPOSITAR cuenta4 5", symbols).success


def test_s6_fondos_insuficientes_en_compilacion(symbols):
    r = sem("RETIRAR cuenta1 6000", symbols)
    assert rules(r) == ["S6"]


def test_s6_simula_saldos_acumulados(symbols):
    # 5000 - 3000 - 3000 < 0
    r = sem("RETIRAR cuenta1 3000\nRETIRAR cuenta1 3000", symbols)
    assert rules(r) == ["S6"] and r.errors[0].line == 2


def test_s6_deposito_previo_habilita_retiro(symbols):
    assert sem("DEPOSITAR cuenta1 2000\nRETIRAR cuenta1 6000", symbols).success


def test_s6_respeta_sobregiro_de_corriente(symbols):
    # cuenta2: 2500 con sobregiro 1000 -> puede quedar en -1000
    assert sem("RETIRAR cuenta2 3500", symbols).success
    assert rules(sem("RETIRAR cuenta2 3500.01", symbols)) == ["S6"]


def test_s6_en_transferencia(symbols):
    assert rules(sem("TRANSFERIR cuenta1 A cuenta2 5001", symbols)) == ["S6"]


def test_s7_email_invalido(symbols):
    r = sem('ENVIAR CORREO A "no-es-correo" MENSAJE "hola"', symbols)
    assert rules(r) == ["S7"]


@pytest.mark.parametrize("email", ["ana@example.com", "a.b+c@sub.dominio.mx"])
def test_s7_email_valido(email, symbols):
    assert sem(f'ENVIAR CORREO A "{email}" MENSAJE "hola"', symbols).success


def test_mensaje_vacio(symbols):
    assert rules(sem('NOTIFICAR "   "', symbols)) == ["S7"]


def test_dentro_de_si_violacion_dinamica_es_advertencia(symbols):
    r = sem("SI cuenta1 > 10 ENTONCES RETIRAR cuenta1 6000", symbols)
    assert r.success
    assert len(r.warnings) == 1 and "S6" in r.warnings[0].message


def test_dentro_de_si_reglas_estaticas_siguen_siendo_error(symbols):
    assert rules(sem("SI cuenta1 > 10 ENTONCES RETIRAR cuenta3 5", symbols)) == ["S4"]


def test_despues_de_si_el_saldo_es_desconocido(symbols):
    # Tras el SI no se sabe si se depositó, así que no se puede afirmar S6
    r = sem("SI cuenta1 > 10 ENTONCES DEPOSITAR cuenta1 2000\nRETIRAR cuenta1 6000", symbols)
    assert r.success


def test_despues_de_si_el_estado_es_desconocido(symbols):
    r = sem("SI cuenta1 > 10 ENTONCES BLOQUEAR cuenta1\nDEPOSITAR cuenta1 5", symbols)
    assert r.success


def test_acumula_todos_los_errores(symbols):
    src = "DEPOSITAR cuenta9 5\nRETIRAR cuenta3 1\nTRANSFERIR cuenta1 A cuenta1 2\nDEPOSITAR cuenta4 1"
    assert rules(sem(src, symbols)) == ["S1", "S4", "S3", "S5"]


def test_semantica_no_modifica_la_tabla_original(symbols):
    sem("RETIRAR cuenta1 100\nBLOQUEAR cuenta2", symbols)
    assert symbols.lookup("cuenta1").saldo == 5000
    assert symbols.lookup("cuenta2").estado == "ACTIVA"
