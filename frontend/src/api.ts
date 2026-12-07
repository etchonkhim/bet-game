import type { Auth, LobbySnapshot } from "./types";

const API_ROOT = "/api";

function csrfToken(): string | null {
  const cookie = document.cookie
    .split("; ")
    .find((item) => item.startsWith("csrftoken="));
  return cookie ? decodeURIComponent(cookie.slice("csrftoken=".length)) : null;
}

function basicHeader(auth: Auth): string {
  const bytes = new TextEncoder().encode(`${auth.username}:${auth.password}`);
  let encoded = "";
  bytes.forEach((byte) => {
    encoded += String.fromCharCode(byte);
  });
  return `Basic ${btoa(encoded)}`;
}

export async function request<T>(
  path: string,
  auth?: Auth,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (auth) headers.set("Authorization", basicHeader(auth));
  if (auth && options.method && options.method !== "GET") {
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
  const response = await request<{ id: number; username: string }>(
    `/auth/${mode}`,
    undefined,
    {
      method: "POST",
      body: JSON.stringify({ username, password }),
    },
  );
  return { ...response, password };
}

export function getLobby(id: number, auth: Auth): Promise<LobbySnapshot> {
  return request<LobbySnapshot>(`/lobbies/${id}/state`, auth);
}

export function post<T>(
  path: string,
  auth: Auth,
  body: object = {},
): Promise<T> {
  return request<T>(path, auth, { method: "POST", body: JSON.stringify(body) });
}
