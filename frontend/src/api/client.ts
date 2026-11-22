import type {
  Account,
  CompileResult,
  ExecuteResponse,
  Execution,
  Notification,
  Transaction,
} from "../types";

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api";

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
    });
  } catch {
    throw new ApiError("No se pudo conectar con el backend. ¿Está corriendo en el puerto 8000?");
  }
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(`Error ${res.status} del backend${text ? `: ${text.slice(0, 200)}` : ""}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  compile: (source: string) =>
    request<CompileResult>("/compile", { method: "POST", body: JSON.stringify({ source }) }),
  execute: (source: string, optimize: boolean) =>
    request<ExecuteResponse>("/execute", {
      method: "POST",
      body: JSON.stringify({ source, optimize }),
    }),
  accounts: () => request<Account[]>("/accounts"),
  transactions: (limit = 50) => request<Transaction[]>(`/transactions?limit=${limit}`),
  notifications: (limit = 50) => request<Notification[]>(`/notifications?limit=${limit}`),
  executions: (limit = 30) => request<Execution[]>(`/executions?limit=${limit}`),
};
