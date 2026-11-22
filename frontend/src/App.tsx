import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api/client";
import { AccountsPanel } from "./components/AccountsPanel";
import { Console } from "./components/Console";
import { ExecutionTrace } from "./components/ExecutionTrace";
import { HistoryPanel } from "./components/HistoryPanel";
import { PipelineViewer } from "./components/PipelineViewer";
import { EXAMPLES } from "./lib/examples";
import type { Account, CompileResult, CompilerError, ExecutionResult } from "./types";

const STORAGE_KEY = "minibank.source";

function loadSource(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) ?? EXAMPLES[0].source;
  } catch {
    return EXAMPLES[0].source;
  }
}

const PHASES = [
  { id: "lexico", label: "Léxico" },
  { id: "sintactico", label: "Sintáctico" },
  { id: "semantico", label: "Semántico" },
  { id: "codigo_intermedio", label: "IR" },
  { id: "optimizacion", label: "Optimización" },
  { id: "ejecucion", label: "VM" },
] as const;

type PhaseState = "done" | "failed" | "pending";

function phaseStates(result: CompileResult | null, execution: ExecutionResult | null): PhaseState[] {
  if (!result) return PHASES.map(() => "pending");
  const stopAt = result.success ? PHASES.length - 1 : PHASES.findIndex((p) => p.id === result.stage);
  return PHASES.map((p, i) => {
    if (p.id === "ejecucion") {
      if (!result.success || !execution) return "pending";
      return execution.status === "OK" ? "done" : "failed";
    }
    if (i < stopAt) return "done";
    if (i === stopAt) return result.success ? "done" : "failed";
    return "pending";
  });
}

export default function App() {
  const [source, setSource] = useState(loadSource);
  const [compileResult, setCompileResult] = useState<CompileResult | null>(null);
  const [execution, setExecution] = useState<ExecutionResult | null>(null);
  const [executedSource, setExecutedSource] = useState<string | null>(null);
  const [executedOptimized, setExecutedOptimized] = useState(true);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [connected, setConnected] = useState(true);
  const [optimize, setOptimize] = useState(true);
  const [busy, setBusy] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [focusLine, setFocusLine] = useState<number | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const compileSeq = useRef(0);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, source);
    } catch {
      /* almacenamiento no disponible: no pasa nada */
    }
  }, [source]);

  // Compilación en vivo: /compile no toca la base de datos
  useEffect(() => {
    const id = setTimeout(() => {
      const seq = ++compileSeq.current;
      api
        .compile(source)
        .then((r) => {
          if (seq !== compileSeq.current) return;
          setCompileResult(r);
          setApiError(null);
        })
        .catch((e: unknown) => setApiError(e instanceof ApiError ? e.message : String(e)));
    }, 300);
    return () => clearTimeout(id);
  }, [source]);

  // Saldos en tiempo real
  useEffect(() => {
    const load = () =>
      api
        .accounts()
        .then((a) => {
          setAccounts(a);
          setConnected(true);
        })
        .catch(() => setConnected(false));
    load();
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, []);

  const execute = async () => {
    setBusy(true);
    try {
      const r = await api.execute(source, optimize);
      compileSeq.current++; // descarta compilaciones en vuelo más antiguas
      setCompileResult(r.compilation);
      setExecution(r.execution);
      setExecutedSource(source);
      setExecutedOptimized(r.optimized);
      if (r.execution) setAccounts(r.execution.accounts);
      setRefreshKey((k) => k + 1);
      setApiError(null);
    } catch (e) {
      setApiError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const runtimeErrors: CompilerError[] =
    execution?.error && executedSource === source ? [execution.error] : [];
  const errors = [...(compileResult?.errors ?? []), ...runtimeErrors];
  const states = phaseStates(compileResult, executedSource === source ? execution : null);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden>
            MB
          </span>
          <div>
            <h1>MiniBank</h1>
            <p>Compilador de un lenguaje de operaciones bancarias</p>
          </div>
        </div>
        <ol className="phases" aria-label="Fases de compilación">
          {PHASES.map((p, i) => (
            <li key={p.id} className={`phase ${states[i]}`}>
              {p.label}
            </li>
          ))}
        </ol>
      </header>

      {apiError && (
        <div className="api-error" role="alert">
          {apiError}
        </div>
      )}

      <main className="layout">
        <div className="area-console">
          <Console
            value={source}
            onChange={setSource}
            errors={errors}
            warnings={compileResult?.warnings ?? []}
            focusLine={focusLine}
            busy={busy}
            optimize={optimize}
            onOptimizeChange={setOptimize}
            onExecute={execute}
            stage={compileResult?.stage ?? null}
          />
        </div>
        <div className="area-accounts">
          <AccountsPanel accounts={accounts} connected={connected} />
        </div>
        <div className="area-pipeline">
          <PipelineViewer result={compileResult} onHoverLine={setFocusLine} />
        </div>
        <div className="area-trace">
          <ExecutionTrace execution={execution} optimized={executedOptimized} onHoverLine={setFocusLine} />
        </div>
        <div className="area-history">
          <HistoryPanel refreshKey={refreshKey} />
        </div>
      </main>
    </div>
  );
}
