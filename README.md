# MiniBank

Compilador completo de un lenguaje de operaciones bancarias. Analiza el programa (léxico, sintáctico
y semántico), genera código intermedio, lo optimiza y lo ejecuta en una máquina virtual dentro de una
transacción de PostgreSQL.

```
DEPOSITAR cuenta1 500
TRANSFERIR cuenta1 A cuenta2 100
SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto"
ENVIAR CORREO A "ana@example.com" MENSAJE "Movimiento registrado"
```

---

## 1. Instalación (una sola vez)

Solo necesitas **Git** y **Docker Desktop**. No hace falta instalar Python, Node ni PostgreSQL:
todo corre dentro de contenedores, con las mismas versiones para todos.

| Programa | Descarga |
|---|---|
| Git | https://git-scm.com/downloads |
| Docker Desktop | https://www.docker.com/products/docker-desktop/ |

En Windows, Docker Desktop pide activar **WSL 2** durante la instalación: acepta y reinicia.

## 2. Ejecutarlo

1. Abre **Docker Desktop** y espera a que diga *Engine running*.
2. En una terminal (PowerShell, Git Bash o la de VS Code):

   ```bash
   git clone https://github.com/Garohe/Automatas-2.git
   cd Automatas-2
   docker compose up --build
   ```

   La primera vez tarda unos minutos porque descarga las imágenes. Está listo cuando aparece
   `Application startup complete`. Deja esa terminal abierta.

3. Abre en el navegador:

   | Qué | URL |
   |---|---|
   | **La aplicación** | http://localhost:3000 |
   | Correos enviados (Mailpit) | http://localhost:8025 |
   | Documentación de la API (Swagger) | http://localhost:8000/docs |

Para detenerlo: `Ctrl + C` en la terminal, o `docker compose down`.
Las siguientes veces basta con `docker compose up` (el `--build` solo si cambió el código).

### Variables de entorno

**No hay que configurar nada.** `docker-compose.yml` ya trae valores por defecto, iguales para todos:

```
POSTGRES_DB=minibank
POSTGRES_USER=minibank
POSTGRES_PASSWORD=minibank_pwd
MAIL_FROM=minibank@minibank.local
```

Solo si quieres cambiar alguno, copia el archivo de ejemplo y edítalo (el `.env` no se sube a Git):

```bash
cp .env.example .env
```

## 3. Cómo usar la aplicación

La pantalla tiene cinco paneles:

- **Programa** (editor). Escribe el código o elige uno en *Cargar ejemplo…*. Se compila
  automáticamente mientras escribes: los errores aparecen abajo con línea y columna, y al hacer clic
  en uno el cursor salta al lugar del error. La barra superior muestra hasta qué fase llegó
  (Léxico → Sintáctico → Semántico → IR → Optimización → VM).
- **Compilador**. Pestañas con el resultado de cada fase: **Tokens**, **AST**, **IR** (código
  intermedio) e **IR optimizado**, que muestra cada optimización aplicada con su justificación y el
  código antes y después. Al pasar el mouse sobre una fila se resalta la línea del programa que la generó.
- **Ejecutar**. El botón (o `Ctrl + Enter`) corre el programa. La casilla *Ejecutar IR optimizado*
  elige si se ejecuta el código optimizado o el original.
- **Máquina virtual**. La traza instrucción por instrucción. Si algo falla (por ejemplo, fondos
  insuficientes), se marca en rojo y **se revierte todo el programa**: ningún saldo cambia.
- **Cuentas** e **Historial**. Saldos actuales (se actualizan solos) y las transacciones,
  notificaciones y ejecuciones registradas en la base de datos.

Los correos de `ENVIAR CORREO` no salen a internet: llegan a Mailpit (http://localhost:8025).

**Recorrido sugerido para la demostración:** carga los ejemplos en orden. *Operaciones básicas* y
*Correo y bloqueo* muestran ejecuciones exitosas; los dos de *Optimización* muestran el reporte del
optimizador; *Rollback en ejecución* muestra la reversión; y los tres de *Errores* muestran los
mensajes de cada fase.

### Cuentas precargadas

| Cuenta | Titular | Tipo | Saldo | Estado | Sobregiro | Notas |
|---|---|---|---:|---|---:|---|
| `cuenta1` | Ana López | AHORRO | 5,000.00 | ACTIVA | 0 | |
| `cuenta2` | Luis Pérez | CORRIENTE | 2,500.00 | ACTIVA | 1,000.00 | puede quedar en negativo hasta -1000 |
| `cuenta3` | María Gómez | INVERSION | 10,000.00 | ACTIVA | 0 | solo recibe: no permite retirar ni transferir desde ella |
| `cuenta4` | Carlos Ruiz | AHORRO | 300.00 | BLOQUEADA | 0 | hay que `ACTIVAR` antes de operar |

## 4. El lenguaje

Una instrucción por línea. Las palabras reservadas van **en mayúsculas**. `#` inicia un comentario.

| Instrucción | Ejemplo |
|---|---|
| Depositar | `DEPOSITAR cuenta1 500` |
| Retirar | `RETIRAR cuenta2 120.50` |
| Transferir | `TRANSFERIR cuenta1 A cuenta2 100` |
| Consultar saldo | `CONSULTAR cuenta1` |
| Listar todas | `LISTAR CUENTAS` |
| Bloquear / activar | `BLOQUEAR cuenta2` · `ACTIVAR cuenta4` |
| Notificación en el panel | `NOTIFICAR "Texto"` |
| Correo | `ENVIAR CORREO A "ana@example.com" MENSAJE "Texto"` |
| Condicional | `SI cuenta1 > 1000 ENTONCES NOTIFICAR "Saldo alto"` |

- Operadores del `SI`: `>` `<` `>=` `<=` `==` `!=`. El `SI` lleva **una** instrucción y no se puede anidar.
- Montos positivos, con máximo 2 decimales. No existen los números negativos.
- Reglas que revisa el análisis semántico: la cuenta existe, está activa, permite la operación, tiene
  fondos suficientes (contando el sobregiro), no se transfiere a sí misma, el monto es válido, el
  correo tiene formato válido y los mensajes no están vacíos.

## 5. Problemas comunes

| Síntoma | Solución |
|---|---|
| `Cannot connect to the Docker daemon` / `docker: command not found` | Docker Desktop no está abierto. Ábrelo y espera a *Engine running*. |
| `port is already allocated` (3000, 8000, 5432, 8025 o 1025) | Otro programa usa ese puerto, a veces un PostgreSQL instalado en tu equipo. Ciérralo o detén ese servicio. |
| La página carga pero el panel Cuentas dice *sin conexión* | El backend sigue arrancando. Espera a `Application startup complete` y recarga. |
| Quiero volver a los saldos iniciales | `docker compose down -v` y luego `docker compose up` (borra la base de datos y la recrea). |
| Algo quedó raro después de actualizar el código (`git pull`) | `docker compose up --build` |

---

## Para desarrollo

### Pruebas

```bash
docker compose exec backend pytest -q
```

Las pruebas de `tests/test_postgres.py` usan PostgreSQL real y **vacían las tablas**, así que solo
corren si se define `TEST_DATABASE_URL`:

```bash
docker compose exec -e TEST_DATABASE_URL=postgresql://minibank:minibank_pwd@postgres:5432/minibank backend pytest -q
docker compose down -v   # después, para recuperar los datos iniciales
```

### Sin Docker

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

### Estructura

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
db/init.sql     esquema de la base de datos y cuentas precargadas
```

### Decisiones de diseño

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
