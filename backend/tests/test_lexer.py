from decimal import Decimal

import pytest

from app.compiler.lexer import tokenize
from app.compiler.tokens import KEYWORDS, TokenType as T


def types(src):
    tokens, errors = tokenize(src)
    assert errors == [], [str(e) for e in errors]
    return [t.type for t in tokens]


@pytest.mark.parametrize("word", sorted(KEYWORDS))
def test_cada_palabra_reservada(word):
    assert types(word) == [KEYWORDS[word], T.EOF]


def test_reservadas_distinguen_mayusculas():
    tokens, _ = tokenize("depositar Si a")
    assert [t.type for t in tokens] == [T.ID, T.ID, T.ID, T.EOF]


def test_identificador_con_digitos_y_guion_bajo():
    tokens, errors = tokenize("cuenta_ahorro_2")
    assert not errors
    assert tokens[0].type == T.ID and tokens[0].value == "cuenta_ahorro_2"


def test_numero_entero_y_decimal():
    tokens, errors = tokenize("500 12.75")
    assert not errors
    assert tokens[0].value == Decimal("500")
    assert tokens[1].value == Decimal("12.75")


def test_cadena_guarda_contenido_sin_comillas():
    tokens, _ = tokenize('"Hola mundo"')
    assert tokens[0].type == T.CADENA
    assert tokens[0].value == "Hola mundo"
    assert tokens[0].lexeme == '"Hola mundo"'


@pytest.mark.parametrize(
    "op,ttype",
    [(">", T.GT), ("<", T.LT), (">=", T.GE), ("<=", T.LE), ("==", T.EQ), ("!=", T.NE)],
)
def test_operadores_relacionales(op, ttype):
    assert types(f"x {op} 5") == [T.ID, ttype, T.NUMERO, T.EOF]


def test_comentarios_y_espacios_se_ignoran():
    assert types("DEPOSITAR\tcuenta1   5 # comentario") == [T.DEPOSITAR, T.ID, T.NUMERO, T.EOF]


def test_newlines_consecutivos_se_colapsan():
    src = "CONSULTAR a\n\n\n# solo comentario\n\nCONSULTAR b"
    assert types(src) == [T.CONSULTAR, T.ID, T.NEWLINE, T.CONSULTAR, T.ID, T.EOF]


def test_newlines_iniciales_y_finales_se_omiten():
    assert types("\n\nLISTAR CUENTAS\n\n") == [T.LISTAR, T.CUENTAS, T.EOF]


def test_crlf_es_un_solo_newline():
    assert types("LISTAR CUENTAS\r\nLISTAR CUENTAS") == [
        T.LISTAR, T.CUENTAS, T.NEWLINE, T.LISTAR, T.CUENTAS, T.EOF
    ]


def test_linea_y_columna():
    tokens, _ = tokenize("LISTAR CUENTAS\n  CONSULTAR cuenta1")
    consultar = tokens[3]
    assert (consultar.line, consultar.column) == (2, 3)
    assert (tokens[4].line, tokens[4].column) == (2, 13)


# ------------------------------------------------------------ errores
def _errors(src):
    _, errors = tokenize(src)
    return errors


def test_caracter_invalido_con_posicion():
    (err,) = _errors("DEPOSITAR cuenta1@ 5")
    assert "'@'" in err.message
    assert (err.line, err.column) == (1, 18)


def test_cadena_sin_cerrar():
    (err,) = _errors('NOTIFICAR "hola\nLISTAR CUENTAS')
    assert "sin cerrar" in err.message
    assert (err.line, err.column) == (1, 11)


def test_exclamacion_suelta():
    (err,) = _errors("SI c ! 5")
    assert "!=" in err.message


def test_igual_simple():
    (err,) = _errors("SI c = 5")
    assert "==" in err.message


def test_numero_terminado_en_punto():
    (err,) = _errors("DEPOSITAR c 12.")
    assert "12." in err.message


def test_numero_sin_parte_entera():
    (err,) = _errors("DEPOSITAR c .5")
    assert ".5" in err.message


def test_identificador_que_empieza_con_digito_es_un_solo_error():
    tokens, errors = tokenize("CONSULTAR 1cuenta")
    assert len(errors) == 1
    assert "1cuenta" in errors[0].message
    # No se generó NUMERO + ID
    assert [t.type for t in tokens] == [T.CONSULTAR, T.EOF]


def test_signo_menos_no_existe():
    (err,) = _errors("DEPOSITAR c -5")
    assert "negativos" in err.message


def test_acumula_todos_los_errores():
    errors = _errors("DEPOSITAR c@ 5\nRETIRAR 1x 3\nNOTIFICAR \"abc")
    assert [e.line for e in errors] == [1, 2, 3]
