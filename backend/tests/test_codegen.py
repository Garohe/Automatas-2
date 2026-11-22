def texts(code):
    return [i.text() for i in code]


def test_depositar(compile_ok):
    assert texts(compile_ok("DEPOSITAR cuenta1 500").ir) == [
        "CHECK_ACTIVE  cuenta1",
        "ADD_FUNDS     cuenta1, 500",
        "LOG_TX        DEPOSITO, _, cuenta1, 500",
        "HALT",
    ]


def test_retirar(compile_ok):
    assert texts(compile_ok("RETIRAR cuenta1 20.5").ir) == [
        "CHECK_ACTIVE  cuenta1",
        "CHECK_BALANCE cuenta1, 20.5",
        "SUB_FUNDS     cuenta1, 20.5",
        "LOG_TX        RETIRO, cuenta1, _, 20.5",
        "HALT",
    ]


def test_transferir(compile_ok):
    assert texts(compile_ok("TRANSFERIR cuenta1 A cuenta2 100").ir) == [
        "CHECK_ACTIVE  cuenta1",
        "CHECK_ACTIVE  cuenta2",
        "CHECK_BALANCE cuenta1, 100",
        "SUB_FUNDS     cuenta1, 100",
        "ADD_FUNDS     cuenta2, 100",
        "LOG_TX        TRANSFERENCIA, cuenta1, cuenta2, 100",
        "HALT",
    ]


def test_condicional(compile_ok):
    assert texts(compile_ok('SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto"').ir) == [
        "LOAD_BAL      t1, cuenta1",
        "COMPARE       t2, t1, >, 1000",
        "JUMP_IF_FALSE t2, L1",
        'NOTIFY        "Saldo alto"',
        "LABEL         L1",
        "HALT",
    ]


def test_temporales_y_etiquetas_son_unicos(compile_ok):
    code = compile_ok("SI cuenta1 > 1 ENTONCES LISTAR CUENTAS\nSI cuenta2 > 1 ENTONCES LISTAR CUENTAS").ir
    labels = [i.args[0] for i in code if i.op.value == "LABEL"]
    temps = [i.args[0] for i in code if i.op.value in ("LOAD_BAL", "COMPARE")]
    assert labels == ["L1", "L2"]
    assert temps == ["t1", "t2", "t3", "t4"]


def test_bloquear_y_activar(compile_ok):
    assert texts(compile_ok("BLOQUEAR cuenta1\nACTIVAR cuenta1").ir) == [
        "SET_STATE     cuenta1, BLOQUEADA",
        "LOG_TX        BLOQUEO, cuenta1, _, _",
        "SET_STATE     cuenta1, ACTIVA",
        "LOG_TX        ACTIVACION, cuenta1, _, _",
        "HALT",
    ]


def test_consultas_y_efectos(compile_ok):
    src = 'CONSULTAR cuenta1\nLISTAR CUENTAS\nENVIAR CORREO A "a@b.com" MENSAJE "hola"'
    assert texts(compile_ok(src).ir) == [
        "QUERY_ACCOUNT cuenta1",
        "LIST_ACCOUNTS",
        'SEND_EMAIL    "a@b.com", "hola"',
        "HALT",
    ]


def test_cada_instruccion_conoce_su_linea(compile_ok):
    code = compile_ok("LISTAR CUENTAS\n\nDEPOSITAR cuenta1 5").ir
    assert [i.line for i in code[:-1]] == [1, 3, 3, 3]


def test_programa_vacio_es_solo_halt(compile_ok):
    assert texts(compile_ok("").ir) == ["HALT"]
