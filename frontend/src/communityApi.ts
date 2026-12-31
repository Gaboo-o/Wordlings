import type { components } from "./schema";
import { request } from "./notebookApi";

type Models = components["schemas"];
export type Submission = Models["Submission"];
export type ReviewItem = Models["ReviewItem"];
export type NotebookEntry = Models["NotebookEntry"];
export type Actions = Models["Actions"];
export type Action = "vote" | "usage" | "bookmark";
export const labels = { usage: "We say this too", vote: "Helpful", bookmark: "Save" };

export const matches = (display_text: string, language_tag: string) =>
  request<Models["Meaning"][]>(
    "definitions/matches?" + new URLSearchParams({ display_text, language_tag }),
  );
export const submit = (body: Submission, csrf: string) =>
  request<Models["Receipt"]>("definitions", { method: "POST", body, csrf });
export const activity = (id: string, signal: AbortSignal) =>
  request<Actions>("me/definitions/" + encodeURIComponent(id), { signal });
export const mark = (id: string, action: Action, on: boolean, csrf: string) =>
  request<Actions>("definitions/" + encodeURIComponent(id) + "/" + action, {
    method: on ? "PUT" : "DELETE",
    csrf,
  });
const after = (cursor?: string) => (cursor ? "?cursor=" + encodeURIComponent(cursor) : "");
export const bookmarks = (signal: AbortSignal, cursor?: string) =>
  request<Models["Page"]>("me/bookmarks" + after(cursor), { signal });
export const pending = (signal: AbortSignal, cursor?: string) =>
  request<Models["Queue"]>("moderation/pending" + after(cursor), { signal });
export const review = (id: string, body: Models["Verdict"], csrf: string) =>
  request<Models["Receipt"]>("moderation/definitions/" + encodeURIComponent(id), {
    method: "PATCH",
    body,
    csrf,
  });

export const languages: Record<string, string> = {
  en: "English",
  pt: "Portuguese",
  es: "Spanish",
  fr: "French",
  it: "Italian",
  de: "German",
  ar: "Arabic",
  zh: "Chinese",
  ja: "Japanese",
  hi: "Hindi",
  ko: "Korean",
  vi: "Vietnamese",
  tl: "Tagalog",
  und: "Mixed or unknown",
};
export const languageName = (tag: string) => languages[tag] ?? tag;
export const refresh = () => window.dispatchEvent(new Event("wordlings-refresh"));
