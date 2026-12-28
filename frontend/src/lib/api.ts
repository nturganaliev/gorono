import type { Session } from "./types";

const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly requestId: string | null,
    readonly details: unknown = null,
  ) {
    super(`API error ${status}: ${code}`);
  }
}

// Memory only: script-readable storage would let an injected script take the login away.
// The refresh token is an HttpOnly cookie this code cannot read.
let accessToken: string | null = null;
let refreshing: Promise<Session | null> | null = null;
let signedOut: () => void = () => {};

/** Called when the backend no longer accepts the login: expired, revoked or suspended. */
export function onSignedOut(listener: () => void) {
  signedOut = listener;
}

export function setAccessToken(token: string | null) {
  accessToken = token;
}

type Options = {
  method?: string;
  body?: unknown;
  cache?: RequestCache;
  /** The answer is a file. */
  file?: boolean;
  /** Work that may take the server longer than usual. */
  slow?: boolean;
};

async function send<T>(
  path: string,
  { method = "GET", body, cache, file, slow = file }: Options,
): Promise<T> {
  const upload = body instanceof Blob;
  const headers: Record<string, string> = {};
  if (upload) headers["Content-Type"] = "application/octet-stream";
  else if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    headers,
    body: upload || body === undefined ? body : JSON.stringify(body),
    cache,
    credentials: "include",
    signal: AbortSignal.timeout(slow ? 60_000 : 15_000),
  });
  if (file && response.ok) return (await response.blob()) as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const code =
      data && typeof data === "object" && "code" in data ? String(data.code) : "http_error";
    const details = data && typeof data === "object" && "details" in data ? data.details : null;
    throw new ApiError(response.status, code, response.headers.get("X-Request-ID"), details);
  }
  return data as T;
}

/** Restores the login from the cookie. Concurrent callers share one request. */
export function refreshSession(): Promise<Session | null> {
  refreshing ??= send<Session>("/auth/refresh", { method: "POST" })
    .then(
      (session) => {
        accessToken = session.access_token;
        return session;
      },
      (error: unknown) => {
        if (error instanceof ApiError && error.status === 401) {
          accessToken = null;
          signedOut();
          return null;
        }
        throw error;
      },
    )
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export async function apiFetch<T>(path: string, options: Options = {}): Promise<T> {
  try {
    return await send<T>(path, options);
  } catch (error) {
    const expired = error instanceof ApiError && error.code === "unauthorized" && accessToken;
    if (!expired || !(await refreshSession())) throw error;
    return send<T>(path, options);
  }
}

/** Saves a file the API makes. A plain link could not carry the access token. */
export async function download(path: string, name: string) {
  const url = URL.createObjectURL(await apiFetch<Blob>(path, { file: true }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function checkReadiness() {
  return apiFetch<{ status: "ok" }>("/health/ready", { cache: "no-store" });
}
