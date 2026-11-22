export interface Account {
  identificador: string;
  titular: string;
  tipo: "AHORRO" | "CORRIENTE" | "INVERSION";
  saldo: number;
  estado: "ACTIVA" | "BLOQUEADA";
  limite_sobregiro: number;
  operaciones_permitidas: string[];
}

export interface CompilerError {
  phase: string;
  message: string;
  line: number | null;
  column: number | null;
}

export interface Token {
  type: string;
  lexeme: string;
  value: string | null;
  line: number;
  column: number;
}

export interface Instr {
  op: string;
  args: unknown[];
  line: number | null;
  source_lines: number[];
  text: string;
}

export interface OptimizationEntry {
  optimizacion: string;
  descripcion: string;
  justificacion: string;
  lineas: number[];
  antes: string[];
  despues: string[];
}

export interface OptimizationReport {
  instrucciones_antes: number;
  instrucciones_despues: number;
  eliminadas: number;
  optimizaciones: OptimizationEntry[];
}

export interface AstNode {
  type: string;
  line: number;
  column: number;
  [key: string]: unknown;
}

export interface CompileResult {
  success: boolean;
  stage: string;
  tokens: Token[];
  ast: AstNode | null;
  ir: Instr[];
  ir_optimized: Instr[];
  optimization_report: OptimizationReport | null;
  errors: CompilerError[];
  warnings: CompilerError[];
}

export type TraceStatus = "ok" | "jump" | "trap" | "commit" | "rollback";

export interface TraceEntry {
  pc: number | null;
  instr: string;
  line: number | null;
  status: TraceStatus;
  detail: string;
  account?: Account;
  accounts?: Account[];
}

export interface Effect {
  id: number | null;
  canal: "PANEL" | "EMAIL";
  destinatario: string | null;
  mensaje: string;
  estado_envio: "PENDIENTE" | "ENVIADO" | "FALLIDO";
  error: string | null;
  line: number | null;
}

export interface ExecutionResult {
  ejecucion_id: string;
  status: "OK" | "ERROR";
  trace: TraceEntry[];
  error: CompilerError | null;
  effects: Effect[];
  accounts: Account[];
}

export interface ExecuteResponse {
  compilation: CompileResult;
  execution: ExecutionResult | null;
  optimized: boolean;
}

export interface Transaction {
  id: number;
  ejecucion_id: string | null;
  tipo: string;
  cuenta_origen: string | null;
  cuenta_destino: string | null;
  monto: number | null;
  saldo_origen: number | null;
  saldo_destino: number | null;
  creado_en: string;
}

export interface Notification {
  id: number;
  ejecucion_id: string | null;
  canal: "PANEL" | "EMAIL";
  destinatario: string | null;
  mensaje: string;
  estado_envio: "PENDIENTE" | "ENVIADO" | "FALLIDO";
  creado_en: string;
}

export interface Execution {
  id: string;
  codigo_fuente: string;
  estado: "OK" | "ERROR";
  error: string | null;
  creado_en: string;
}
