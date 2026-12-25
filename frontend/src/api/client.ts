// One place for base URL, auth, timeouts and error shape. The bearer token lives only in this module's memory: it is
// never written to storage or put in a URL, so a page reload logs you out (the trade-off for no XSS-readable token).
const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api";

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const setToken = (t: string | null) => { token = t; };
export const hasToken = () => token !== null;
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn; };
export const authHeader = (): Record<string, string> => (token ? { Authorization: `Bearer ${token}` } : {});
export const apiUrl = (path: string) => `${BASE}${path}`;

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: Record<string, unknown> = {}) {
    super(message);
  }
  get retryAfter(): number | null {
    const v = this.details.retry_after_seconds;
    return typeof v === "number" ? v : null;
  }
}

export async function errorFrom(res: Response): Promise<ApiError> {
  let code = "HTTP_ERROR", message = `Request failed (${res.status}).`, details: Record<string, unknown> = {};
  try {
    const body = await res.json();
    if (body?.error) { code = body.error.code ?? code; message = body.error.message ?? message; details = body.error.details ?? {}; }
  } catch { /* not JSON: keep the generic message, never show raw bodies */ }
  if (res.status === 401 && token) onUnauthorized?.();
  return new ApiError(res.status, code, message, details);
}

type Options = { method?: string; body?: unknown; query?: Record<string, string | number | boolean | undefined | null>; timeoutMs?: number };

export async function api<T>(path: string, { method = "GET", body, query, timeoutMs = 20_000 }: Options = {}): Promise<T> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) if (v !== undefined && v !== null && v !== "" && v !== false) qs.set(k, String(v));
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(apiUrl(path) + (qs.size ? `?${qs}` : ""), {
      method, signal: controller.signal,
      headers: { ...authHeader(), ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) throw await errorFrom(res);
    return (await res.json()) as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (controller.signal.aborted) throw new ApiError(0, "TIMEOUT", "The server took too long to answer.");
    throw new ApiError(0, "NETWORK", "Can't reach the server. Check your connection.");
  } finally {
    clearTimeout(timer);
  }
}
