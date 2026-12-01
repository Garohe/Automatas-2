"""Máquina virtual transaccional que ejecuta el IR.

Garantías:
* Atomicidad: todo el programa corre en UNA transacción. Cualquier TRAP
  (cuenta bloqueada, fondos insuficientes) o error de la base de datos provoca
  ROLLBACK total; la ejecución fallida se registra aparte con su traza.
* Concurrencia: antes de ejecutar se bloquean (FOR UPDATE) todas las cuentas
  que el programa menciona, en orden alfabético, y se trabaja sobre los datos
  reales de la base, no sobre el snapshot usado al compilar.
* Efectos externos: NOTIFY y SEND_EMAIL se encolan y se despachan tras el
  COMMIT, en orden. Si el SMTP falla, el correo queda FALLIDO pero la
  transacción ya confirmada no se revierte.
"""
from __future__ import annotations

import logging
import operator
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from ..compiler.ir import Instr, Op, format_amount
from ..compiler.symbol_table import AccountSymbol
from ..db.repository import Repository, RepositoryError, UnitOfWork
from ..services.mailer import Mailer
from .effects import EffectQueue

log = logging.getLogger(__name__)

_COMPARATORS = {
    ">": operator.gt, "<": operator.lt, ">=": operator.ge,
    "<=": operator.le, "==": operator.eq, "!=": operator.ne,
}

# Operandos que son identificadores de cuenta, por opcode
_ACCOUNT_ARGS = {
    Op.CHECK_ACTIVE: (0,), Op.CHECK_BALANCE: (0,), Op.SUB_FUNDS: (0,), Op.ADD_FUNDS: (0,),
    Op.LOAD_BAL: (1,), Op.QUERY_ACCOUNT: (0,), Op.SET_STATE: (0,),
}


class VMTrap(Exception):
    def __init__(self, message: str, pc: int, instr: Instr):
        super().__init__(message)
        self.message = message
        self.pc = pc
        self.instr = instr


def _money(d: Decimal) -> str:
    return f"{d:.2f}"


@dataclass
class ExecutionResult:
    ejecucion_id: str
    status: str  # OK | ERROR
    trace: list[dict] = field(default_factory=list)
    error: dict | None = None
    effects: list[dict] = field(default_factory=list)
    accounts: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ejecucion_id": self.ejecucion_id,
            "status": self.status,
            "trace": self.trace,
            "error": self.error,
            "effects": self.effects,
            "accounts": self.accounts,
        }


def involved_accounts(code: list[Instr]) -> list[str]:
    names = set()
    for ins in code:
        for idx in _ACCOUNT_ARGS.get(ins.op, ()):
            names.add(ins.args[idx])
        if ins.op == Op.LOG_TX:
            names.update(a for a in ins.args[1:3] if a)
    return sorted(names)


class VirtualMachine:
    def __init__(self, repository: Repository, mailer: Mailer, max_steps: int = 10_000):
        self.repo = repository
        self.mailer = mailer
        self.max_steps = max_steps

    # ------------------------------------------------------------------ API
    def run(self, code: list[Instr], source: str) -> ExecutionResult:
        ejecucion_id = str(uuid.uuid4())
        trace: list[dict] = []
        effects = EffectQueue()

        try:
            with self.repo.transaction() as uow:
                uow.insert_execution(ejecucion_id, source, "OK")
                accounts = uow.lock_accounts(involved_accounts(code))
                self._execute(code, uow, accounts, trace, effects, ejecucion_id)
                for eff in effects:
                    eff.notification_id = uow.insert_notification(
                        ejecucion_id, eff.canal, eff.destinatario, eff.mensaje
                    )
                trace.append({"pc": None, "instr": "COMMIT", "line": None, "status": "commit",
                              "detail": "Transacción confirmada"})
                uow.finish_execution(ejecucion_id, trace)
        except VMTrap as trap:
            trace.append({
                "pc": trap.pc, "instr": trap.instr.text(), "line": trap.instr.line,
                "status": "trap", "detail": trap.message,
            })
            trace.append({"pc": None, "instr": "ROLLBACK", "line": None, "status": "rollback",
                          "detail": "Se revirtieron todos los cambios del programa"})
            return self._failure(ejecucion_id, source, trace, trap.message, trap.instr.line)
        except RepositoryError as exc:
            message = f"error de la base de datos: {exc}"
            trace.append({"pc": None, "instr": "ROLLBACK", "line": None, "status": "rollback",
                          "detail": message})
            return self._failure(ejecucion_id, source, trace, message, None)

        self._dispatch(effects)
        return ExecutionResult(
            ejecucion_id=ejecucion_id,
            status="OK",
            trace=trace,
            effects=[e.to_dict() for e in effects],
            accounts=self.repo.list_accounts(),
        )

    # ------------------------------------------------------------ internals
    def _failure(self, ejecucion_id, source, trace, message, line) -> ExecutionResult:
        self.repo.record_failed_execution(ejecucion_id, source, trace, message)
        return ExecutionResult(
            ejecucion_id=ejecucion_id,
            status="ERROR",
            trace=trace,
            error={"phase": "ejecucion", "message": message, "line": line, "column": None},
            accounts=self.repo.list_accounts(),
        )

    def _dispatch(self, effects: EffectQueue) -> None:
        """Entrega de efectos tras el COMMIT, en orden de aparición."""
        for eff in effects:
            if eff.canal == "EMAIL":
                try:
                    self.mailer.send(eff.destinatario, eff.mensaje)
                    eff.estado_envio = "ENVIADO"
                except Exception as exc:  # noqa: BLE001 - cualquier fallo SMTP
                    eff.estado_envio = "FALLIDO"
                    eff.error = str(exc) or type(exc).__name__
                    log.warning("no se pudo enviar el correo a %s: %r", eff.destinatario, exc)
            else:
                eff.estado_envio = "ENVIADO"
            try:
                self.repo.update_notification_status(eff.notification_id, eff.estado_envio)
            except Exception:  # noqa: BLE001 - el estado de envío no debe tumbar la respuesta
                pass

    def _account(self, accounts: dict[str, AccountSymbol], name: str, pc: int, ins: Instr) -> AccountSymbol:
        acc = accounts.get(name)
        if acc is None:
            raise VMTrap(f"la cuenta '{name}' no existe en la base de datos", pc, ins)
        return acc

    def _execute(
        self, code: list[Instr], uow: UnitOfWork, accounts: dict[str, AccountSymbol],
        trace: list[dict], effects: EffectQueue, ejecucion_id: str,
    ) -> None:
        labels = {ins.args[0]: idx for idx, ins in enumerate(code) if ins.op == Op.LABEL}
        temps: dict[str, Decimal | bool] = {}
        pc = 0
        steps = 0

        while pc < len(code):
            steps += 1
            ins = code[pc]
            if steps > self.max_steps:
                raise VMTrap("se excedió el número máximo de pasos", pc, ins)
            entry = {"pc": pc, "instr": ins.text(), "line": ins.line, "status": "ok", "detail": ""}
            op, args = ins.op, ins.args
            next_pc = pc + 1

            if op == Op.CHECK_ACTIVE:
                acc = self._account(accounts, args[0], pc, ins)
                if acc.estado == "BLOQUEADA":
                    raise VMTrap(f"la cuenta '{acc.identificador}' está BLOQUEADA", pc, ins)
                entry["detail"] = f"{acc.identificador} está ACTIVA"

            elif op == Op.CHECK_BALANCE:
                acc = self._account(accounts, args[0], pc, ins)
                monto = args[1]
                if acc.saldo - monto < -acc.limite_sobregiro:
                    raise VMTrap(
                        f"fondos insuficientes en '{acc.identificador}': saldo {_money(acc.saldo)}, "
                        f"monto {_money(monto)}, sobregiro permitido {_money(acc.limite_sobregiro)}",
                        pc, ins,
                    )
                entry["detail"] = (
                    f"{acc.identificador}: {_money(acc.saldo)} - {_money(monto)} >= "
                    f"-{_money(acc.limite_sobregiro)}"
                )

            elif op in (Op.ADD_FUNDS, Op.SUB_FUNDS):
                acc = self._account(accounts, args[0], pc, ins)
                before = acc.saldo
                acc.saldo = before + args[1] if op == Op.ADD_FUNDS else before - args[1]
                uow.update_account(acc)
                entry["detail"] = f"saldo {acc.identificador}: {_money(before)} → {_money(acc.saldo)}"

            elif op == Op.LOAD_BAL:
                acc = self._account(accounts, args[1], pc, ins)
                temps[args[0]] = acc.saldo
                entry["detail"] = f"{args[0]} ← {_money(acc.saldo)}"

            elif op == Op.COMPARE:
                dest, src, rel, value = args
                result = _COMPARATORS[rel](temps[src], value)
                temps[dest] = result
                entry["detail"] = (
                    f"{dest} ← {_money(temps[src])} {rel} {format_amount(value)} = "
                    f"{'verdadero' if result else 'falso'}"
                )

            elif op == Op.JUMP_IF_FALSE:
                if not temps[args[0]]:
                    next_pc = labels[args[1]]
                    entry["status"] = "jump"
                    entry["detail"] = f"condición falsa: salta a {args[1]}"
                else:
                    entry["detail"] = "condición verdadera: continúa"

            elif op == Op.LABEL:
                entry["detail"] = f"etiqueta {args[0]}"

            elif op == Op.QUERY_ACCOUNT:
                acc = self._account(accounts, args[0], pc, ins)
                entry["account"] = acc.to_dict()
                entry["detail"] = (
                    f"{acc.identificador} | {acc.titular} | {acc.tipo} | "
                    f"saldo {_money(acc.saldo)} | {acc.estado}"
                )

            elif op == Op.LIST_ACCOUNTS:
                listing = [accounts.get(a.identificador, a) for a in uow.all_accounts()]
                entry["accounts"] = [a.to_dict() for a in listing]
                entry["detail"] = f"{len(listing)} cuentas"

            elif op == Op.SET_STATE:
                acc = self._account(accounts, args[0], pc, ins)
                before = acc.estado
                acc.estado = args[1]
                uow.update_account(acc)
                entry["detail"] = f"estado {acc.identificador}: {before} → {acc.estado}"

            elif op == Op.LOG_TX:
                tipo, origen, destino, monto = args
                saldo_o = accounts[origen].saldo if origen else None
                saldo_d = accounts[destino].saldo if destino else None
                uow.insert_transaction(ejecucion_id, tipo, origen, destino, monto, saldo_o, saldo_d)
                entry["detail"] = f"registrada transacción {tipo}"

            elif op == Op.NOTIFY:
                effects.notify(args[0], ins.line)
                entry["detail"] = "notificación encolada (se entrega tras el COMMIT)"

            elif op == Op.SEND_EMAIL:
                effects.email(args[0], args[1], ins.line)
                entry["detail"] = f"correo a {args[0]} encolado (se envía tras el COMMIT)"

            elif op == Op.HALT:
                entry["detail"] = "fin del programa"
                trace.append(entry)
                return

            else:  # pragma: no cover - el codegen no produce otros opcodes
                raise VMTrap(f"opcode desconocido {op}", pc, ins)

            trace.append(entry)
            pc = next_pc
