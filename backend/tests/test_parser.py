from decimal import Decimal

import pytest

from app.compiler import ast_nodes as ast
from app.compiler.lexer import tokenize
from app.compiler.parser import parse


def parse_ok(src):
    tokens, lex_errors = tokenize(src)
    assert not lex_errors
    program, errors = parse(tokens)
    assert errors == [], [str(e) for e in errors]
    return program


def parse_errors(src):
    tokens, lex_errors = tokenize(src)
    assert not lex_errors
    _, errors = parse(tokens)
    return errors


def test_programa_vacio():
    assert parse_ok("").sentencias == []
    assert parse_ok("\n\n# nada\n").sentencias == []


def test_depositar():
    (s,) = parse_ok("DEPOSITAR cuenta1 500").sentencias
    assert isinstance(s, ast.Depositar)
    assert s.cuenta.name == "cuenta1" and s.monto.value == Decimal("500")


def test_retirar():
    (s,) = parse_ok("RETIRAR cuenta1 20.5").sentencias
    assert isinstance(s, ast.Retirar) and s.monto.value == Decimal("20.5")


def test_transferir():
    (s,) = parse_ok("TRANSFERIR cuenta1 A cuenta2 100").sentencias
    assert isinstance(s, ast.Transferir)
    assert (s.origen.name, s.destino.name, s.monto.value) == ("cuenta1", "cuenta2", Decimal("100"))


@pytest.mark.parametrize(
    "src,cls",
    [
        ("CONSULTAR cuenta1", ast.Consultar),
        ("LISTAR CUENTAS", ast.ListarCuentas),
        ("BLOQUEAR cuenta1", ast.Bloquear),
        ("ACTIVAR cuenta1", ast.Activar),
        ('NOTIFICAR "hola"', ast.Notificar),
        ('ENVIAR CORREO A "a@b.com" MENSAJE "hola"', ast.EnviarCorreo),
    ],
)
def test_sentencias_simples(src, cls):
    (s,) = parse_ok(src).sentencias
    assert isinstance(s, cls)


def test_correo_campos():
    (s,) = parse_ok('ENVIAR CORREO A "ana@x.com" MENSAJE "Su saldo"').sentencias
    assert s.destinatario.value == "ana@x.com" and s.mensaje.value == "Su saldo"


def test_condicional():
    (s,) = parse_ok('SI cuenta1 >= 1000 ENTONCES NOTIFICAR "alto"').sentencias
    assert isinstance(s, ast.Condicional)
    assert s.operador == ">=" and s.valor.value == Decimal("1000")
    assert isinstance(s.cuerpo, ast.Notificar)


def test_varias_sentencias_y_lineas_en_blanco():
    prog = parse_ok("\nDEPOSITAR a 1\n\n\nRETIRAR a 1\n")
    assert len(prog.sentencias) == 2
    assert prog.sentencias[1].line == 5


def test_ast_serializa_a_json():
    data = parse_ok("TRANSFERIR a A b 5").to_dict()
    stmt = data["sentencias"][0]
    assert stmt["type"] == "Transferir"
    assert stmt["origen"] == {"type": "Identificador", "name": "a", "line": 1, "column": 12}
    assert stmt["monto"]["value"] == "5"


# ------------------------------------------------------------ errores
def test_falta_monto_al_final_reporta_fin_de_entrada():
    (err,) = parse_errors("DEPOSITAR cuenta1")
    assert "fin de la entrada" in err.message


def test_falta_monto_antes_de_newline_reporta_fin_de_linea():
    (err,) = parse_errors("DEPOSITAR cuenta1\nLISTAR CUENTAS")
    assert "fin de línea" in err.message and err.line == 1


def test_falta_a_en_transferir():
    (err,) = parse_errors("TRANSFERIR c1 c2 100")
    assert "'A'" in err.message and err.column == 15


def test_dos_instrucciones_en_una_linea():
    (err,) = parse_errors("LISTAR CUENTAS CONSULTAR c")
    assert "fin de línea" in err.message


def test_condicional_anidado_prohibido():
    (err,) = parse_errors("SI a > 1 ENTONCES SI a > 2 ENTONCES LISTAR CUENTAS")
    assert "anidados" in err.message


def test_condicional_sin_operador():
    (err,) = parse_errors("SI a 5 ENTONCES LISTAR CUENTAS")
    assert "operador relacional" in err.message


def test_condicional_sin_entonces():
    (err,) = parse_errors("SI a > 5 LISTAR CUENTAS")
    assert "'ENTONCES'" in err.message


def test_sugerencia_de_mayusculas():
    (err,) = parse_errors("depositar cuenta1 5")
    assert "DEPOSITAR" in err.message


def test_instruccion_que_no_inicia_con_palabra_reservada():
    (err,) = parse_errors("cuenta1 500")
    assert "se esperaba una instrucción" in err.message


def test_recuperacion_por_linea_reporta_varios_errores():
    src = "DEPOSITAR 5\nLISTAR CUENTAS\nRETIRAR a\nTRANSFERIR a b 5\nCONSULTAR a"
    errors = parse_errors(src)
    assert [e.line for e in errors] == [1, 3, 4]


def test_recuperacion_conserva_sentencias_validas():
    tokens, _ = tokenize("DEPOSITAR 5\nLISTAR CUENTAS")
    program, errors = parse(tokens)
    assert len(errors) == 1
    assert isinstance(program.sentencias[0], ast.ListarCuentas)
