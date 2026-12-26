const CSRF_HEADERS = {
  "X-Requested-With": "document-quality-gate",
};

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") {
      return body.detail;
    }
    return JSON.stringify(body.detail ?? body);
  } catch {
    return response.statusText;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.method && init.method !== "GET") {
    headers.set("X-Requested-With", CSRF_HEADERS["X-Requested-With"]);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });
  if (response.status === 401 && path !== "/api/auth/login" && path !== "/api/auth/refresh") {
    const refreshed = await fetch("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: CSRF_HEADERS,
    });
    if (refreshed.ok) {
      const retry = await fetch(path, { ...init, headers, credentials: "include" });
      if (!retry.ok) {
        throw new ApiError(retry.status, await parseError(retry));
      }
      if (retry.status === 204) {
        return undefined as T;
      }
      return (await retry.json()) as T;
    }
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseError(response));
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function imageUrl(pageId: string): string {
  return `/api/pages/${pageId}/image`;
}
