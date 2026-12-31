import type { components } from "./schema";

export type Meaning = components["schemas"]["Meaning"];
export type Label = components["schemas"]["Label"];
export type Page = components["schemas"]["Page"];

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(
      status === 404
        ? "This entry is unavailable."
        : status === 422
          ? "Enter a word or phrase of up to 200 characters."
          : "The dictionary is unavailable. Please try again.",
    );
  }
}

async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch("/api" + path, { signal, headers: { Accept: "application/json" } });
  if (!response.ok) throw new ApiError(response.status);
  if (!response.headers.get("content-type")?.includes("application/json")) throw new ApiError(502);
  return response.json();
}

export function search(q: string, signal?: AbortSignal, cursor?: string) {
  const params = new URLSearchParams({ q });
  if (cursor) params.set("cursor", cursor);
  return read<Page>("/terms?" + params, signal);
}
export const discover = (signal: AbortSignal) => read<Label[]>("/discover", signal);
export const meaning = (id: string, signal: AbortSignal) =>
  read<Meaning>("/definitions/" + encodeURIComponent(id), signal);
export const term = (id: string, signal: AbortSignal) =>
  read<Meaning[]>("/terms/" + encodeURIComponent(id), signal);
export const related = (id: string, signal: AbortSignal) =>
  read<Meaning[]>("/definitions/" + encodeURIComponent(id) + "/related", signal);
