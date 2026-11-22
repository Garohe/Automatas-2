// Resaltado de sintaxis solo visual para el editor. El análisis léxico real
// (con sus errores) lo hace el backend.

export const KEYWORDS = new Set([
  "DEPOSITAR", "RETIRAR", "TRANSFERIR", "CONSULTAR", "LISTAR", "CUENTAS",
  "BLOQUEAR", "ACTIVAR", "NOTIFICAR", "ENVIAR", "CORREO", "MENSAJE",
  "SI", "ENTONCES", "A",
]);

export type Span = { text: string; cls: string };

const PATTERN = /(#.*)|("[^"\n]*"?)|(\d+(?:\.\d+)?)|([A-Za-z][A-Za-z0-9_]*)|(>=|<=|==|!=|[<>])|(\s+)|(.)/g;

export function highlightLine(line: string): Span[] {
  const spans: Span[] = [];
  for (const m of line.matchAll(PATTERN)) {
    const [text, comment, str, num, word, op, ws] = m;
    let cls = "tk-bad";
    if (comment) cls = "tk-comment";
    else if (str) cls = "tk-string";
    else if (num) cls = "tk-number";
    else if (word) cls = KEYWORDS.has(word) ? "tk-keyword" : "tk-ident";
    else if (op) cls = "tk-op";
    else if (ws) cls = "";
    spans.push({ text, cls });
  }
  return spans;
}
