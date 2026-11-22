import { useEffect, useRef, useState } from "react";
import type { Account } from "../types";

export const money = (n: number) =>
  n.toLocaleString("es-MX", { style: "currency", currency: "MXN", minimumFractionDigits: 2 });

interface Props {
  accounts: Account[];
  connected: boolean;
}

export function AccountsPanel({ accounts, connected }: Props) {
  // Guarda el saldo anterior para mostrar la variación tras cada cambio
  const prev = useRef<Record<string, number>>({});
  const [deltas, setDeltas] = useState<Record<string, number>>({});

  useEffect(() => {
    const changes: Record<string, number> = {};
    for (const a of accounts) {
      const before = prev.current[a.identificador];
      if (before !== undefined && Math.abs(before - a.saldo) > 0.001) {
        changes[a.identificador] = a.saldo - before;
      }
      prev.current[a.identificador] = a.saldo;
    }
    if (Object.keys(changes).length) {
      setDeltas(changes);
      const t = setTimeout(() => setDeltas({}), 2500);
      return () => clearTimeout(t);
    }
  }, [accounts]);

  return (
    <section className="panel accounts" aria-label="Cuentas">
      <header className="panel-head">
        <h2>Cuentas</h2>
        <span className={`live ${connected ? "on" : "off"}`}>
          {connected ? "en vivo" : "sin conexión"}
        </span>
      </header>
      <ul className="account-list">
        {accounts.map((a) => {
          const delta = deltas[a.identificador];
          return (
            <li key={a.identificador} className={`account ${a.estado === "BLOQUEADA" ? "blocked" : ""}`}>
              <div className="account-top">
                <code className="account-id">{a.identificador}</code>
                <span className={`badge tipo-${a.tipo.toLowerCase()}`}>{a.tipo}</span>
                <span className={`badge estado-${a.estado.toLowerCase()}`}>{a.estado}</span>
              </div>
              <div className="account-holder">{a.titular}</div>
              <div className="account-balance">
                <span className={a.saldo < 0 ? "neg" : ""}>{money(a.saldo)}</span>
                {delta !== undefined && (
                  <span className={`delta ${delta > 0 ? "up" : "down"}`}>
                    {delta > 0 ? "+" : "−"}
                    {money(Math.abs(delta))}
                  </span>
                )}
              </div>
              <div className="account-meta">
                {a.limite_sobregiro > 0 ? `Sobregiro hasta ${money(a.limite_sobregiro)}` : "Sin sobregiro"}
                {" · "}
                {a.operaciones_permitidas
                  .map((o) => o.replace("TRANSFERIR_", "TRANSF. ").toLowerCase())
                  .join(", ")}
              </div>
            </li>
          );
        })}
        {accounts.length === 0 && <li className="empty">No hay cuentas cargadas.</li>}
      </ul>
    </section>
  );
}
