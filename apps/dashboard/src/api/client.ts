const TASKCORE_BASE = "/api/taskcore";
const DASHBOARD_BASE = "/api/dashboard";

function normalizePath(path: string): string {
  if (path.startsWith("/")) {
    return path;
  }
  return `/${path}`;
}

function buildErrorMessage(status: number, body: unknown): string {
  if (body && typeof body === "object") {
    const message = (body as { message?: unknown }).message;
    if (typeof message === "string" && message.trim().length > 0) {
      return message;
    }
  }
  return `HTTP ${status}`;
}

export async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers ?? undefined);
  if (!headers.has("Content-Type") && init?.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(url, {
    ...init,
    credentials: "include",
    headers,
  });

  if (res.status === 401) {
    window.location.href = `https://auth.futarchy.ai/login?return=${encodeURIComponent(window.location.href)}`;
    throw new Error("Unauthorized");
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(buildErrorMessage(res.status, body));
  }

  return (await res.json()) as T;
}

export const taskcore = {
  get: <T>(path: string) => fetchJSON<T>(`${TASKCORE_BASE}${normalizePath(path)}`),
  post: <T>(path: string, body: unknown) =>
    fetchJSON<T>(`${TASKCORE_BASE}${normalizePath(path)}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export const dashboard = {
  get: <T>(path: string) => fetchJSON<T>(`${DASHBOARD_BASE}${normalizePath(path)}`),
  put: <T>(path: string, body: unknown) =>
    fetchJSON<T>(`${DASHBOARD_BASE}${normalizePath(path)}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
};
