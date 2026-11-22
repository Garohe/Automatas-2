import { useState } from "react";
import type { AstNode, CompileResult, Instr } from "../types";

type Tab = "tokens" | "ast" | "ir" | "opt";

interface Props {
  result: CompileResult | null;
  onHoverLine: (line: number | null) => void;
}

export function PipelineViewer({ result, onHoverLine }: Props) {
  const [tab, setTab] = useState<Tab>("ir");
  const report = result?.optimization_report;

  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: "tokens", label: "Tokens", count: result?.tokens.length },
    { id: "ast", label: "AST" },
    { id: "ir", label: "IR", count: result?.ir.length || undefined },
    { id: "opt", label: "IR optimizado", count: result?.ir_optimized.length || undefined },
  ];

  return (
    <section className="panel pipeline" aria-label="Fases del compilador">
      <header className="panel-head">
        <h2>Compilador</h2>
        <div className="tabs" role="tablist">
          {tabs.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              className={`tab ${tab === t.id ? "active" : ""}`}
              onClick={() => setTab(t.id)}
            >
              {t.label}
              {t.count !== undefined && <span className="count">{t.count}</span>}
            </button>
          ))}
        </div>
      </header>

      <div className="panel-body" onMouseLeave={() => onHoverLine(null)}>
        {!result && <p className="empty">Escribe un programa para ver cada fase.</p>}
        {result && tab === "tokens" && <TokenTable result={result} onHoverLine={onHoverLine} />}
        {result && tab === "ast" &&
          (result.ast ? (
            <div className="ast">
              <AstTree node={result.ast} onHoverLine={onHoverLine} />
            </div>
          ) : (
            <StageBlocked result={result} what="el AST" />
          ))}
        {result && tab === "ir" &&
          (result.ir.length ? (
            <IrList code={result.ir} onHoverLine={onHoverLine} />
          ) : (
            <StageBlocked result={result} what="el código intermedio" />
          ))}
        {result && tab === "opt" &&
          (report ? (
            <div className="opt">
              <div className="opt-summary">
                <strong>{report.instrucciones_antes}</strong> → <strong>{report.instrucciones_despues}</strong>{" "}
                instrucciones
                {report.eliminadas > 0 && <span className="saved">−{report.eliminadas}</span>}
              </div>
              <IrList code={result.ir_optimized} onHoverLine={onHoverLine} />
              <h3 className="opt-title">Optimizaciones aplicadas</h3>
              {report.optimizaciones.length === 0 && (
                <p className="empty">Ninguna optimización aplicable a este programa.</p>
              )}
              {report.optimizaciones.map((o, i) => (
                <article
                  key={i}
                  className="opt-card"
                  onMouseEnter={() => onHoverLine(o.lineas[0] ?? null)}
                >
                  <div className="opt-kind">
                    {o.optimizacion}
                    <span className="opt-lines">línea{o.lineas.length > 1 ? "s" : ""} {o.lineas.join(", ")}</span>
                  </div>
                  <p className="opt-desc">{o.descripcion}</p>
                  <p className="opt-just">{o.justificacion}</p>
                  <div className="opt-diff">
                    <pre className="before">{o.antes.join("\n")}</pre>
                    <pre className="after">{o.despues.length ? o.despues.join("\n") : "(eliminado)"}</pre>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <StageBlocked result={result} what="la optimización" />
          ))}
      </div>
    </section>
  );
}

function StageBlocked({ result, what }: { result: CompileResult; what: string }) {
  return (
    <p className="empty">
      No se generó {what}: la compilación se detuvo en la fase <strong>{result.stage}</strong> por{" "}
      {result.errors.length} error{result.errors.length === 1 ? "" : "es"}.
    </p>
  );
}

function TokenTable({ result, onHoverLine }: Props & { result: CompileResult }) {
  return (
    <table className="grid tokens">
      <thead>
        <tr>
          <th>#</th>
          <th>Tipo</th>
          <th>Lexema</th>
          <th>Valor</th>
          <th>Pos.</th>
        </tr>
      </thead>
      <tbody>
        {result.tokens.map((t, i) => (
          <tr key={i} onMouseEnter={() => onHoverLine(t.line)}>
            <td className="muted">{i + 1}</td>
            <td>
              <span className={`tok-type tok-${t.type.toLowerCase()}`}>{t.type}</span>
            </td>
            <td>
              <code>{t.lexeme}</code>
            </td>
            <td>
              <code className="muted">{t.value ?? ""}</code>
            </td>
            <td className="muted">
              {t.line}:{t.column}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function IrList({ code, onHoverLine }: { code: Instr[]; onHoverLine: (l: number | null) => void }) {
  return (
    <ol className="ir">
      {code.map((ins, i) => {
        const [op, ...rest] = ins.text.split(/\s+(?=\S)/);
        return (
          <li
            key={i}
            className={`ir-row op-${ins.op.toLowerCase()} ${ins.source_lines.length > 1 ? "merged" : ""}`}
            onMouseEnter={() => onHoverLine(ins.line)}
          >
            <span className="ir-pc">{String(i).padStart(2, "0")}</span>
            <span className="ir-op">{op}</span>
            <span className="ir-args">{rest.join(" ")}</span>
            {ins.line != null && (
              <span className="ir-src">
                L{ins.source_lines.length > 1 ? ins.source_lines.join(",") : ins.line}
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}

const LEAF_TYPES = new Set(["Identificador", "Numero", "Cadena"]);

function leafLabel(node: AstNode): string {
  if (node.type === "Identificador") return String(node.name);
  if (node.type === "Numero") return String(node.value);
  if (node.type === "Cadena") return `"${String(node.value)}"`;
  return node.type;
}

function AstTree({ node, label, onHoverLine }: { node: AstNode; label?: string; onHoverLine: (l: number | null) => void }) {
  const [open, setOpen] = useState(true);
  const children: [string, AstNode][] = [];
  const attrs: [string, string][] = [];

  for (const [key, val] of Object.entries(node)) {
    if (key === "type" || key === "line" || key === "column") continue;
    if (Array.isArray(val)) {
      val.forEach((v, i) => children.push([`${key}[${i}]`, v as AstNode]));
    } else if (val && typeof val === "object") {
      children.push([key, val as AstNode]);
    } else {
      attrs.push([key, String(val)]);
    }
  }

  if (LEAF_TYPES.has(node.type)) {
    return (
      <div className="ast-node leaf" onMouseEnter={() => onHoverLine(node.line)}>
        {label && <span className="ast-key">{label}:</span>}
        <span className="ast-type">{node.type}</span>
        <code className="ast-val">{leafLabel(node)}</code>
      </div>
    );
  }

  return (
    <div className="ast-node">
      <button
        className="ast-head"
        onClick={() => setOpen(!open)}
        onMouseEnter={() => onHoverLine(node.type === "Programa" ? null : node.line)}
        aria-expanded={open}
      >
        <span className="ast-caret">{children.length ? (open ? "▾" : "▸") : "·"}</span>
        {label && <span className="ast-key">{label}:</span>}
        <span className="ast-type">{node.type}</span>
        {attrs.map(([k, v]) => (
          <span key={k} className="ast-attr">
            {k}=<code>{v}</code>
          </span>
        ))}
        <span className="ast-pos">
          {node.line}:{node.column}
        </span>
      </button>
      {open && children.length > 0 && (
        <div className="ast-children">
          {children.map(([k, child]) => (
            <AstTree key={k} node={child} label={k} onHoverLine={onHoverLine} />
          ))}
        </div>
      )}
    </div>
  );
}
