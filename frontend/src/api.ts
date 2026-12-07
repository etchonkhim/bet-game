import type { Auth, LobbySnapshot } from "./types";

const API_ROOT = "/api";

function csrfToken(): string | null {
  const cookie = document.cookie
    .split("; ")
    .find((item) => item.startsWith("csrftoken="));
  return cookie ? decodeURIComponent(cookie.slice("csrftoken=".length)) : null;
}

export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.method && options.method !== "GET") {
    const token = csrfToken();
    if (token) headers.set("X-CSRFToken", token);
  }
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_ROOT}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  const payload: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail =
      typeof payload === "object" &&
      payload !== null &&
      "detail" in payload &&
      typeof payload.detail === "string"
        ? payload.detail
        : "The request could not be completed.";
    throw new Error(detail);
  }
  return payload as T;
}

export async function authenticate(
  mode: "login" | "register",
  username: string,
  password: string,
): Promise<Auth> {
  await request<{ authenticated: boolean }>("/auth/session");
  const response = await request<{ id: number; username: string }>(
    `/auth/${mode}`,
    {
      method: "POST",
      body: JSON.stringify({ username, password }),
    },
  );
  return response;
}

export async function getSession(): Promise<Auth | null> {
  const session = await request<
    { authenticated: false } | { authenticated: true; id: number; username: string }
  >("/auth/session");
  return session.authenticated
    ? { id: session.id, username: session.username }
    : null;
}

export function getLobby(id: number): Promise<LobbySnapshot> {
  return request<LobbySnapshot>(`/lobbies/${id}/state`);
}

export function post<T>(path: string, body: object = {}): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}
