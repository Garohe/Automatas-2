import { useMemo, useRef } from "react";
import type { CompilerError } from "../types";
import { highlightLine } from "../lib/highlight";
import { EXAMPLES } from "../lib/examples";

interface Props {
  value: string;
  onChange: (value: string) => void;
  errors: CompilerError[];
  warnings: CompilerError[];
  focusLine: number | null;
  busy: boolean;
  optimize: boolean;
  onOptimizeChange: (value: boolean) => void;
  onExecute: () => void;
  stage: string | null;
}

const PHASE_LABEL: Record<string, string> = {
  lexico: "Léxico",
  sintactico: "Sintáctico",
  semantico: "Semántico",
  ejecucion: "Ejecución",
};

export function Console(props: Props) {
  const { value, onChange, errors, warnings, focusLine, busy } = props;
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const preRef = useRef<HTMLPreElement>(null);
  const gutterRef = useRef<HTMLDivElement>(null);

  const lines = useMemo(() => value.split("\n"), [value]);
  const errorLines = useMemo(() => new Set(errors.map((e) => e.line)), [errors]);
  const warnLines = useMemo(() => new Set(warnings.map((e) => e.line)), [warnings]);

  const syncScroll = () => {
    const ta = textareaRef.current;
    if (!ta) return;
    if (preRef.current) {
      preRef.current.scrollTop = ta.scrollTop;
      preRef.current.scrollLeft = ta.scrollLeft;
    }
    if (gutterRef.current) gutterRef.current.scrollTop = ta.scrollTop;
  };

  const jumpTo = (line: number | null, column: number | null) => {
    const ta = textareaRef.current;
    if (!ta || line == null) return;
    let offset = 0;
    for (let i = 0; i < line - 1 && i < lines.length; i++) offset += lines[i].length + 1;
    offset += Math.max(0, (column ?? 1) - 1);
    ta.focus();
    ta.setSelectionRange(offset, offset);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (!busy) props.onExecute();
    }
  };

  const status =
    errors.length > 0
      ? `${errors.length} error${errors.length > 1 ? "es" : ""} · fase ${PHASE_LABEL[errors[0].phase] ?? errors[0].phase}`
      : props.stage === "completo"
        ? "Compila sin errores"
        : "";

  return (
    <section className="panel console" aria-label="Editor del programa">
      <header className="panel-head">
        <h2>Programa</h2>
        <select
          className="examples"
          aria-label="Cargar un ejemplo"
          value=""
          onChange={(e) => {
            const ex = EXAMPLES[Number(e.target.value)];
            if (ex) onChange(ex.source);
          }}
        >
          <option value="" disabled>
            Cargar ejemplo…
          </option>
          {EXAMPLES.map((ex, i) => (
            <option key={ex.name} value={i}>
              {ex.name}
            </option>
          ))}
        </select>
      </header>

      <div className="editor">
        <div className="gutter" ref={gutterRef} aria-hidden>
          {lines.map((_, i) => {
            const n = i + 1;
            const cls = errorLines.has(n) ? "err" : warnLines.has(n) ? "warn" : "";
            return (
              <div key={n} className={`gutter-line ${cls} ${focusLine === n ? "focus" : ""}`}>
                {n}
              </div>
            );
          })}
        </div>
        <div className="code-area">
          <pre ref={preRef} className="highlight" aria-hidden>
            {lines.map((line, i) => {
              const n = i + 1;
              const cls = errorLines.has(n) ? "err" : warnLines.has(n) ? "warn" : "";
              return (
                <div key={i} className={`hl-line ${cls} ${focusLine === n ? "focus" : ""}`}>
                  {highlightLine(line).map((s, j) =>
                    s.cls ? (
                      <span key={j} className={s.cls}>
                        {s.text}
                      </span>
                    ) : (
                      s.text
                    ),
                  )}
                  {line.length === 0 ? " " : null}
                </div>
              );
            })}
          </pre>
          <textarea
            ref={textareaRef}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onScroll={syncScroll}
            onKeyDown={onKeyDown}
            spellCheck={false}
            autoCapitalize="off"
            autoComplete="off"
            wrap="off"
            aria-label="Código fuente"
          />
        </div>
      </div>

      <footer className="console-actions">
        <span className={`compile-status ${errors.length ? "bad" : "good"}`}>{status}</span>
        <label className="toggle">
          <input
            type="checkbox"
            checked={props.optimize}
            onChange={(e) => props.onOptimizeChange(e.target.checked)}
          />
          Ejecutar IR optimizado
        </label>
        <button className="btn primary" onClick={props.onExecute} disabled={busy}>
          {busy ? "Ejecutando…" : "Ejecutar"}
          <kbd>Ctrl ↵</kbd>
        </button>
      </footer>

      {(errors.length > 0 || warnings.length > 0) && (
        <ul className="diagnostics">
          {errors.map((e, i) => (
            <li key={`e${i}`} className="diag err">
              <button onClick={() => jumpTo(e.line, e.column)}>
                <span className="diag-pos">
                  {e.line != null ? `${e.line}:${e.column ?? ""}` : "—"}
                </span>
                <span className="diag-phase">{PHASE_LABEL[e.phase] ?? e.phase}</span>
                <span className="diag-msg">{e.message}</span>
              </button>
            </li>
          ))}
          {warnings.map((w, i) => (
            <li key={`w${i}`} className="diag warn">
              <button onClick={() => jumpTo(w.line, w.column)}>
                <span className="diag-pos">{w.line != null ? `${w.line}:${w.column ?? ""}` : "—"}</span>
                <span className="diag-phase">Advertencia</span>
                <span className="diag-msg">{w.message}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
