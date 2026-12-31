import type { components } from "./schema";

type Schemas = components["schemas"];
export type Identity = Schemas["Identity"];
export type Story = Schemas["Story"];
export type WordPage = Schemas["WordPage"];

export class NotebookError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type Options = {
  method?: "GET" | "POST" | "PUT" | "DELETE" | "PATCH";
  csrf?: string;
  body?: object;
  signal?: AbortSignal;
};
export async function request<T>(
  path: string,
  { method = "GET", csrf, body, signal }: Options = {},
): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (csrf) headers.set("X-CSRFToken", csrf);
  if (body) headers.set("Content-Type", "application/json");
  const response = await fetch("/api/" + path, {
    method,
    headers,
    signal,
    credentials: "same-origin",
    cache: "no-store",
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    let message = error.message || "Please try again.";
    if (response.status === 422 && path.startsWith("auth/"))
      message = "Check your username and passphrase.";
    throw new NotebookError(response.status, message);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
export const identity = (signal: AbortSignal) => request<Identity>("auth/me", { signal });
export const authenticate = (
  mode: "signup" | "login",
  csrf: string,
  body: Schemas["Credentials"],
) => request<Identity>("auth/" + mode, { method: "POST", csrf, body });
export const logout = (csrf: string) => request<Identity>("auth/logout", { method: "POST", csrf });
export const list = (signal: AbortSignal, cursor?: string) =>
  request<WordPage>("me/words" + (cursor ? "?cursor=" + encodeURIComponent(cursor) : ""), {
    signal,
  });
const entry = (id: string) => "me/stories/" + encodeURIComponent(id);
export const read = (id: string, signal: AbortSignal) => request<Story>(entry(id), { signal });
export const save = (id: string, csrf: string, story: string) =>
  request<Story>(entry(id), { method: "PUT", csrf, body: { story } });
export const remove = (id: string, csrf: string) =>
  request<void>(entry(id), { method: "DELETE", csrf });
