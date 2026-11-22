import type { ExecutionResult } from "../types";
import { money } from "./AccountsPanel";

interface Props {
  execution: ExecutionResult | null;
  optimized: boolean;
  onHoverLine: (line: number | null) => void;
}

const STATUS_LABEL: Record<string, string> = {
  ENVIADO: "enviado",
  FALLIDO: "falló",
  PENDIENTE: "pendiente",
};

export function ExecutionTrace({ execution, optimized, onHoverLine }: Props) {
  return (
    <section className="panel trace" aria-label="Traza de la máquina virtual">
      <header className="panel-head">
        <h2>Máquina virtual</h2>
        {execution && (
          <span className={`result-badge ${execution.status === "OK" ? "ok" : "bad"}`}>
            {execution.status === "OK" ? "COMMIT" : "ROLLBACK"}
          </span>
        )}
      </header>
      <div className="panel-body" onMouseLeave={() => onHoverLine(null)}>
        {!execution && (
          <p className="empty">
            Pulsa <strong>Ejecutar</strong> para correr el programa en una transacción. Si una instrucción
            falla, se revierte todo.
          </p>
        )}
        {execution && (
          <>
            <div className="trace-meta">
              <span>
                IR {optimized ? "optimizado" : "original"} · {execution.trace.filter((t) => t.pc !== null).length}{" "}
                pasos
              </span>
              <code title={execution.ejecucion_id}>{execution.ejecucion_id.slice(0, 8)}</code>
            </div>

            {execution.error && (
              <div className="trap-box" role="alert">
                <strong>TRAP{execution.error.line ? ` en la línea ${execution.error.line}` : ""}:</strong>{" "}
                {execution.error.message}. No se guardó ningún cambio y no se envió ninguna notificación.
              </div>
            )}

            <ol className="trace-list">
              {execution.trace.map((t, i) => (
                <li key={i} className={`trace-row st-${t.status}`} onMouseEnter={() => onHoverLine(t.line)}>
                  <span className="ir-pc">{t.pc === null ? "··" : String(t.pc).padStart(2, "0")}</span>
                  <code className="trace-instr">{t.instr}</code>
                  <span className="trace-detail">{t.detail}</span>
                  {t.account && (
                    <div className="trace-extra">
                      <AccountRow a={t.account} />
                    </div>
                  )}
                  {t.accounts && (
                    <div className="trace-extra">
                      {t.accounts.map((a) => (
                        <AccountRow key={a.identificador} a={a} />
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ol>

            {execution.effects.length > 0 && (
              <>
                <h3 className="sub">Efectos despachados tras el COMMIT</h3>
                <ul className="effects">
                  {execution.effects.map((e, i) => (
                    <li key={i} className={`effect ${e.estado_envio.toLowerCase()}`}>
                      <span className="badge">{e.canal === "EMAIL" ? "Correo" : "Panel"}</span>
                      <span className="effect-msg">
                        {e.destinatario && <code>{e.destinatario}</code>} {e.mensaje}
                      </span>
                      <span className="effect-state" title={e.error ?? undefined}>
                        {STATUS_LABEL[e.estado_envio]}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </div>
    </section>
  );
}

function AccountRow({ a }: { a: { identificador: string; titular: string; tipo: string; saldo: number; estado: string } }) {
  return (
    <div className="mini-account">
      <code>{a.identificador}</code>
      <span>{a.titular}</span>
      <span className="muted">{a.tipo}</span>
      <span className={a.saldo < 0 ? "neg" : ""}>{money(a.saldo)}</span>
      <span className={a.estado === "BLOQUEADA" ? "neg" : "muted"}>{a.estado}</span>
    </div>
  );
}
