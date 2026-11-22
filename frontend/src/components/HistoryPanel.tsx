import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Execution, Notification, Transaction } from "../types";
import { money } from "./AccountsPanel";

type Tab = "tx" | "notif" | "exec";

interface Props {
  refreshKey: number;
}

const time = (iso: string) =>
  new Date(iso).toLocaleString("es-MX", { dateStyle: "short", timeStyle: "medium" });

export function HistoryPanel({ refreshKey }: Props) {
  const [tab, setTab] = useState<Tab>("tx");
  const [txs, setTxs] = useState<Transaction[]>([]);
  const [notifs, setNotifs] = useState<Notification[]>([]);
  const [execs, setExecs] = useState<Execution[]>([]);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      Promise.all([api.transactions(), api.notifications(), api.executions()])
        .then(([t, n, e]) => {
          if (cancelled) return;
          setTxs(t);
          setNotifs(n);
          setExecs(e);
        })
        .catch(() => undefined);
    load();
    const id = setInterval(load, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [refreshKey]);

  return (
    <section className="panel history" aria-label="Historial">
      <header className="panel-head">
        <h2>Historial</h2>
        <div className="tabs" role="tablist">
          {(
            [
              ["tx", "Transacciones", txs.length],
              ["notif", "Notificaciones", notifs.length],
              ["exec", "Ejecuciones", execs.length],
            ] as const
          ).map(([id, label, count]) => (
            <button
              key={id}
              role="tab"
              aria-selected={tab === id}
              className={`tab ${tab === id ? "active" : ""}`}
              onClick={() => setTab(id)}
            >
              {label}
              <span className="count">{count}</span>
            </button>
          ))}
        </div>
      </header>
      <div className="panel-body table-scroll">
        {tab === "tx" && (
          <table className="grid">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Tipo</th>
                <th>Origen</th>
                <th>Destino</th>
                <th className="num">Monto</th>
                <th className="num">Saldo origen</th>
                <th className="num">Saldo destino</th>
              </tr>
            </thead>
            <tbody>
              {txs.map((t) => (
                <tr key={t.id}>
                  <td className="muted">{time(t.creado_en)}</td>
                  <td>
                    <span className={`badge tx-${t.tipo.toLowerCase()}`}>{t.tipo}</span>
                  </td>
                  <td>{t.cuenta_origen ?? "—"}</td>
                  <td>{t.cuenta_destino ?? "—"}</td>
                  <td className="num">{t.monto != null ? money(t.monto) : "—"}</td>
                  <td className="num muted">{t.saldo_origen != null ? money(t.saldo_origen) : ""}</td>
                  <td className="num muted">{t.saldo_destino != null ? money(t.saldo_destino) : ""}</td>
                </tr>
              ))}
              {txs.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty">
                    Aún no hay transacciones.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
        {tab === "notif" && (
          <table className="grid">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Canal</th>
                <th>Destinatario</th>
                <th>Mensaje</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {notifs.map((n) => (
                <tr key={n.id}>
                  <td className="muted">{time(n.creado_en)}</td>
                  <td>{n.canal === "EMAIL" ? "Correo" : "Panel"}</td>
                  <td>{n.destinatario ?? "—"}</td>
                  <td>{n.mensaje}</td>
                  <td>
                    <span className={`badge envio-${n.estado_envio.toLowerCase()}`}>{n.estado_envio}</span>
                  </td>
                </tr>
              ))}
              {notifs.length === 0 && (
                <tr>
                  <td colSpan={5} className="empty">
                    Aún no hay notificaciones.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
        {tab === "exec" && (
          <table className="grid">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Estado</th>
                <th>Programa</th>
                <th>Error</th>
              </tr>
            </thead>
            <tbody>
              {execs.map((e) => (
                <tr key={e.id}>
                  <td className="muted">{time(e.creado_en)}</td>
                  <td>
                    <span className={`badge exec-${e.estado.toLowerCase()}`}>{e.estado}</span>
                  </td>
                  <td>
                    <code className="src-preview" title={e.codigo_fuente}>
                      {e.codigo_fuente
                        .split("\n")
                        .filter((l) => l.trim() && !l.trim().startsWith("#"))
                        .join(" ⏎ ")}
                    </code>
                  </td>
                  <td className="muted">{e.error ?? ""}</td>
                </tr>
              ))}
              {execs.length === 0 && (
                <tr>
                  <td colSpan={4} className="empty">
                    Aún no hay ejecuciones.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
