# MiniBank

Compilador completo de un DSL de operaciones bancarias: análisis léxico, sintáctico y semántico,
generación de código intermedio (TAC), optimización y una máquina virtual que ejecuta el programa en
una transacción de PostgreSQL.

```
DEPOSITAR cuenta1 500
TRANSFERIR cuenta1 A cuenta2 100
SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto"
ENVIAR CORREO A "ana@example.com" MENSAJE "Movimiento registrado"
```

## Arranque

```bash
cp .env.example .env          # opcional
docker compose up --build
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API (Swagger) | http://localhost:8000/docs |
| Mailpit (correos enviados) | http://localhost:8025 |
| PostgreSQL | `localhost:5432` (minibank / minibank_pwd) |

Para volver a los datos iniciales: `docker compose down -v && docker compose up --build`.

### Desarrollo sin Docker

```bash
# Backend (sin DATABASE_URL usa un repositorio en memoria con las mismas 4 cuentas)
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend (http://localhost:5173, /api se reenvía a localhost:8000)
cd frontend
npm install
npm run dev
```

## Pruebas

```bash
docker compose exec backend pytest -q
```

Las pruebas de `tests/test_postgres.py` usan PostgreSQL real y **vacían las tablas**, así que solo
corren si se define `TEST_DATABASE_URL`:

```bash
docker compose exec -e TEST_DATABASE_URL=postgresql://minibank:minibank_pwd@postgres:5432/minibank backend pytest -q
docker compose down -v   # después, para recuperar los datos iniciales
```

## Estructura

```
backend/app/
├── compiler/   lexer (autómata a mano) · parser LL(1) · semántica · IR · codegen · optimizador · pipeline
├── vm/         máquina virtual transaccional y cola de efectos (NOTIFY / SEND_EMAIL)
├── db/         repositorio PostgreSQL y repositorio en memoria (misma interfaz)
├── services/   cliente SMTP (Mailpit)
└── api/        FastAPI: /compile /execute /accounts /transactions /notifications /executions /health
frontend/src/
├── components/ Console · AccountsPanel · PipelineViewer · ExecutionTrace · HistoryPanel
└── api, types, lib
```

## Decisiones de diseño

- **Errores acumulados.** El lexer y el parser reportan todos los errores con línea y columna; el
  parser se recupera por línea (modo pánico). La compilación se detiene en la primera fase con errores
  para no generar errores en cascada.
- **Dos momentos para validar.** La semántica simula saldos y estados sobre una copia de la tabla de
  símbolos en el código incondicional (`RETIRAR cuenta1 6000` falla al compilar). Dentro de un `SI`
  una posible violación es solo una advertencia, y después del `SI` esos valores pasan a ser
  desconocidos; la VM revalida con `CHECK_ACTIVE` / `CHECK_BALANCE` sobre las filas bloqueadas con
  `FOR UPDATE` (en orden alfabético, para evitar deadlocks).
- **Atomicidad.** Todo el programa es una transacción: cualquier `TRAP` revierte todo, y la ejecución
  fallida se registra aparte con su traza.
- **Efectos después del COMMIT.** `NOTIFY` y `SEND_EMAIL` se encolan y se entregan solo si la
  transacción se confirmó, en orden. Si el SMTP falla, el correo queda `FALLIDO` y la transacción no se
  revierte.
- **Optimizaciones** (cada una queda en el reporte con su justificación):
  1. *Fusión de fondos*: depósitos o retiros consecutivos sobre la misma cuenta. El log registra un
     solo movimiento neto por grupo.
  2. *Código muerto*: condicionales decidibles por el invariante `saldo >= -limite_sobregiro` (en
     cuentas sin sobregiro, `SI c < 0` es siempre falso y `SI c >= 0` siempre verdadero). Nunca se usa
     el saldo del snapshot.
  3. *Consultas redundantes*: `CONSULTAR`/`LISTAR` repetidos sin escrituras en medio.
- **Equivalencia comprobada**: un test parametrizado ejecuta 10 programas con y sin optimizar
  (incluidos programas que fallan) y compara saldos, estados, notificaciones y correos.
