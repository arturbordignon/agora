/**
 * Typed client for the AGORA HTTP API.
 *
 * Types come from `schema.d.ts`, generated from the server's OpenAPI schema
 * (`pnpm --filter @agora/api-client generate`). CI fails if it is stale.
 */
import type { components } from "./schema";

export type Schemas = components["schemas"];

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export interface ClientOptions {
  /** Origin of the API. Empty means same origin (the web app). */
  baseUrl?: string;
  /** Session token or agent key. Browsers use the session cookie instead. */
  token?: string;
  fetch?: typeof fetch;
}

type Query = Record<string, string | number | boolean | undefined | null>;

export interface RequestOptions {
  query?: Query;
  body?: unknown;
  headers?: Record<string, string>;
}

function buildUrl(baseUrl: string, path: string, query?: Query): string {
  const url = `${baseUrl}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

export function createClient(options: ClientOptions = {}) {
  const baseUrl = options.baseUrl ?? "";
  const doFetch = options.fetch ?? globalThis.fetch.bind(globalThis);

  async function request<T>(method: string, path: string, opts: RequestOptions = {}): Promise<T> {
    const headers: Record<string, string> = {
      Accept: "application/json",
      // Required by the API for cookie-authenticated writes (CSRF protection).
      "X-Agora-Client": "web",
      ...opts.headers,
    };
    if (options.token) headers.Authorization = `Bearer ${options.token}`;
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    const response = await doFetch(buildUrl(baseUrl, path, opts.query), {
      method,
      headers,
      credentials: "include",
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    });
    if (response.status === 204) return undefined as T;
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      const error = (payload as { error?: { code?: string; message?: string } } | null)?.error;
      const detail = (payload as { detail?: Array<{ msg?: string; loc?: unknown[] }> } | null)
        ?.detail;
      const message =
        error?.message ??
        (Array.isArray(detail) && detail[0]?.msg
          ? `${String(detail[0].loc?.slice(-1)[0] ?? "input")}: ${detail[0].msg}`
          : `Request failed (${response.status})`);
      throw new ApiError(response.status, error?.code ?? "request_failed", message);
    }
    return payload as T;
  }

  return {
    get: <T>(path: string, query?: Query) => request<T>("GET", path, { query }),
    post: <T>(path: string, body?: unknown, headers?: Record<string, string>) =>
      request<T>("POST", path, { body, headers }),
    patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, { body }),
    put: <T>(path: string, body?: unknown) => request<T>("PUT", path, { body }),
    delete: <T>(path: string) => request<T>("DELETE", path),
  };
}

export type Client = ReturnType<typeof createClient>;
