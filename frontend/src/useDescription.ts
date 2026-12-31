import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { identity, request } from "./notebookApi";
import type { components } from "./schema";

type Provider = components["schemas"]["Options"]["provider"];
export type Answer = components["schemas"]["Matches"];
type Completed = { sequence: number; description: string; answer: Answer };

// Keep the description and its answer in memory only. History stores an opaque
// sequence number. Navigation, re-renders and refreshes cannot resubmit text.
export function useDescription() {
  const [provider, setProvider] = useState<Provider>("off");
  const [active, setActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [last, setLast] = useState<Completed>();
  const location = useLocation();
  const navigate = useNavigate();
  const serial = useRef(0);
  const pending = useRef<AbortController | null>(null);
  const requested =
    location.pathname === "/search" &&
    new URLSearchParams(location.search).get("mode") === "meaning";
  const result = requested && last && last.sequence === location.state?.sequence ? last : undefined;
  useEffect(() => {
    const controller = new AbortController();
    request<components["schemas"]["Options"]>("search/options", { signal: controller.signal })
      .then((info) => {
        if (!controller.signal.aborted) setProvider(info.provider);
      })
      .catch(() => {
        /* Keyword search remains usable. */
      });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    setActive(requested);
    setBusy(false);
    setError("");
    if (!requested) setLast(undefined);
    return () => {
      pending.current?.abort();
      pending.current = null;
    };
  }, [location.key, requested]);

  function select(on: boolean) {
    pending.current?.abort();
    pending.current = null;
    setActive(on);
    setBusy(false);
    setError("");
  }
  async function submit(q: string) {
    if (pending.current || provider === "off") return;
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    setBusy(true);
    setError("");
    try {
      const session = await identity(signal);
      const answer = await request<Answer>("search/meaning", {
        signal,
        method: "POST",
        csrf: session.csrf_token,
        body: { provider, q },
      });
      if (signal.aborted) return;
      const sequence = ++serial.current;
      setLast({ description: q, answer, sequence });
      navigate("/search?mode=meaning", { state: { sequence } });
    } catch {
      if (!signal.aborted) setError("Couldn’t reach the dictionary. Try again or switch to Words.");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
  }
  return {
    provider,
    active: active && provider !== "off",
    select,
    submit,
    busy,
    error,
    requested,
    result,
  };
}

export function noteFor(answer: Answer) {
  const why: Record<string, string> = {
    limit: "Search limit reached. Try again in a minute.",
    indexing: "The first meanings are still being indexed.",
    timeout: "Meaning search timed out.",
    quota: "The AI service reached its usage limit.",
    changed: "Search settings changed. Refresh before trying again.",
  };
  return (
    (why[answer.reason ?? ""] ?? "Meaning search is unavailable.") + " Used word matching instead."
  );
}
