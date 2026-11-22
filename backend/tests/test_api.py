def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "repository": "InMemoryRepository", "database": True}


def test_compile_devuelve_todos_los_artefactos(client):
    r = client.post("/compile", json={"source": "DEPOSITAR cuenta1 5\nDEPOSITAR cuenta1 5"})
    body = r.json()
    assert r.status_code == 200 and body["success"] and body["stage"] == "completo"
    assert body["tokens"][0]["type"] == "DEPOSITAR"
    assert body["ast"]["type"] == "Programa"
    assert len(body["ir"]) == 7 and len(body["ir_optimized"]) == 4
    assert body["optimization_report"]["optimizaciones"][0]["optimizacion"] == "Fusión de fondos"


def test_compile_no_toca_la_base_de_datos(client, repo):
    client.post("/compile", json={"source": "DEPOSITAR cuenta1 5"})
    assert repo.list_transactions() == [] and repo.list_executions() == []


def test_compile_error_lexico(client):
    body = client.post("/compile", json={"source": "DEPOSITAR cuenta1@ 5"}).json()
    assert not body["success"] and body["stage"] == "lexico"
    assert body["errors"][0] == {
        "phase": "lexico", "message": "carácter inválido '@'", "line": 1, "column": 18,
    }


def test_compile_error_sintactico(client):
    body = client.post("/compile", json={"source": "TRANSFERIR a b 5"}).json()
    assert body["stage"] == "sintactico" and body["errors"][0]["phase"] == "sintactico"
    assert body["tokens"]  # los tokens sí se devuelven


def test_compile_error_semantico(client):
    body = client.post("/compile", json={"source": "RETIRAR cuenta1 6000"}).json()
    assert body["stage"] == "semantico" and body["ast"] is not None and body["ir"] == []


def test_compile_advertencias(client):
    body = client.post("/compile", json={"source": "SI cuenta1 > 1 ENTONCES DEPOSITAR cuenta4 1"}).json()
    assert body["success"] and body["warnings"][0]["message"].startswith("S5")


def test_execute_ok(client, mailer):
    src = 'TRANSFERIR cuenta1 A cuenta2 100\nENVIAR CORREO A "ana@x.com" MENSAJE "Listo"'
    body = client.post("/execute", json={"source": src}).json()
    assert body["optimized"] is True
    exe = body["execution"]
    assert exe["status"] == "OK"
    saldos = {a["identificador"]: a["saldo"] for a in exe["accounts"]}
    assert saldos["cuenta1"] == 4900 and saldos["cuenta2"] == 2600
    assert mailer.sent == [("ana@x.com", "Listo")]


def test_execute_sin_optimizar(client):
    body = client.post("/execute", json={"source": "DEPOSITAR cuenta1 1\nDEPOSITAR cuenta1 1", "optimize": False}).json()
    assert body["optimized"] is False and body["execution"]["status"] == "OK"
    assert len([t for t in body["execution"]["trace"] if t["instr"].startswith("ADD_FUNDS")]) == 2


def test_execute_con_error_de_compilacion_no_ejecuta(client, repo):
    body = client.post("/execute", json={"source": "DEPOSITAR cuenta9 5"}).json()
    assert body["execution"] is None and not body["compilation"]["success"]
    assert repo.list_executions() == []


def test_execute_error_en_ejecucion(client):
    body = client.post("/execute", json={"source": "SI cuenta1 > 1 ENTONCES RETIRAR cuenta1 99999"}).json()
    exe = body["execution"]
    assert exe["status"] == "ERROR" and exe["error"]["phase"] == "ejecucion"


def test_accounts(client):
    data = client.get("/accounts").json()
    assert [a["identificador"] for a in data] == ["cuenta1", "cuenta2", "cuenta3", "cuenta4"]
    assert data[1]["limite_sobregiro"] == 1000


def test_transactions_notifications_executions(client):
    client.post("/execute", json={"source": 'DEPOSITAR cuenta1 5\nNOTIFICAR "hola"'})
    assert client.get("/transactions").json()[0]["tipo"] == "DEPOSITO"
    assert client.get("/notifications").json()[0]["mensaje"] == "hola"
    assert client.get("/executions").json()[0]["estado"] == "OK"


def test_validacion_de_entrada(client):
    assert client.post("/compile", json={}).status_code == 422
    assert client.get("/transactions?limit=0").status_code == 422
