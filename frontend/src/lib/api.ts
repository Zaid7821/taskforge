/**
 * Thin fetch wrapper for the aionos API.
 * - Same-origin (/api is rewritten to FastAPI by Next.js), cookies are first-party.
 * - Sends the double-submit CSRF token on unsafe methods.
 * - On 401, performs one refresh-token rotation and retries the request once.
 */

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function csrfToken(): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie.match(/(?:^|;\s*)orbit_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : undefined;
}

let refreshing: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": csrfToken() ?? "" },
    })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => {
        setTimeout(() => (refreshing = null), 0);
      });
  }
  return refreshing;
}

type Options = Omit<RequestInit, "body"> & { body?: unknown; query?: Record<string, unknown>; raw?: boolean };

function buildUrl(path: string, query?: Record<string, unknown>) {
  const url = path.startsWith("/api") ? path : `/api/v1${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((item) => params.append(k, String(item)));
    else params.set(k, typeof v === "object" ? JSON.stringify(v) : String(v));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

export async function api<T = unknown>(path: string, opts: Options = {}, retried = false): Promise<T> {
  const { body, query, raw, headers, ...rest } = opts;
  const method = (rest.method ?? "GET").toUpperCase();
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const h: Record<string, string> = { Accept: "application/json", ...(headers as Record<string, string>) };
  if (body !== undefined && !isForm) h["Content-Type"] = "application/json";
  if (method !== "GET" && method !== "HEAD") h["X-CSRF-Token"] = csrfToken() ?? "";

  const res = await fetch(buildUrl(path, query), {
    ...rest,
    method,
    credentials: "same-origin",
    headers: h,
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  });

  if (res.status === 401 && !retried && !path.startsWith("/auth/login") && !path.startsWith("/auth/refresh")) {
    if (await refreshSession()) return api<T>(path, opts, true);
  }
  if (!res.ok) {
    let payload: { error?: { code?: string; message?: string; details?: unknown } } = {};
    try {
      payload = await res.json();
    } catch {
      /* non-JSON error */
    }
    const err = payload.error ?? {};
    throw new ApiError(res.status, err.code ?? "http_error", err.message ?? res.statusText, err.details);
  }
  if (raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const get = <T>(path: string, query?: Record<string, unknown>) => api<T>(path, { query });
export const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", body });
export const patch = <T>(path: string, body?: unknown) => api<T>(path, { method: "PATCH", body });
export const put = <T>(path: string, body?: unknown) => api<T>(path, { method: "PUT", body });
export const del = <T = void>(path: string) => api<T>(path, { method: "DELETE" });

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "validation_failed" && Array.isArray(err.details) && err.details.length) {
      const first = err.details[0] as { loc?: string[]; msg?: string };
      const field = first.loc?.slice(-1)[0];
      return field ? `${field}: ${first.msg}` : (first.msg ?? err.message);
    }
    return err.message;
  }
  return err instanceof Error ? err.message : "Something went wrong";
}
