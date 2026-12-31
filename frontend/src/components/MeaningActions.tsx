import { useEffect, useState } from "react";
import * as api from "../communityApi";
import type { Meaning } from "../api";
import { Icon } from "./Icon";
import css from "./Community.module.css";

export type UpdateCounts = (
  id: string,
  counts: Pick<Meaning, "usage_count" | "helpful_count">,
) => void;
export function MeaningActions({
  id,
  login,
  update,
}: {
  id: string;
  login: () => void;
  update: UpdateCounts;
}) {
  const [state, setState] = useState<api.Actions>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let controller: AbortController | undefined;
    function load() {
      controller?.abort();
      controller = new AbortController();
      const { signal } = controller;
      setState(undefined);
      setError("");
      api
        .activity(id, signal)
        .then((data) => {
          if (!signal.aborted) {
            setState(data);
            update(id, data);
          }
        })
        .catch(() => {
          if (!signal.aborted) setError("Could not load your selections.");
        });
    }
    const channel =
      typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("wordlings-session") : null;
    if (channel) channel.onmessage = load;
    window.addEventListener("wordlings-refresh", load);
    window.addEventListener("pageshow", load);
    load();
    return () => {
      controller?.abort();
      channel?.close();
      window.removeEventListener("wordlings-refresh", load);
      window.removeEventListener("pageshow", load);
    };
  }, [id, attempt, update]);
  async function toggle(key: api.Action) {
    if (busy || !state) return;
    if (!state.csrf_token) {
      login();
      return;
    }
    setBusy(true);
    setError("");
    try {
      const next = await api.mark(id, key, !state[key], state.csrf_token);
      setState(next);
      update(id, next);
    } catch {
      setError("Could not confirm this change.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className={css.actions} role="group" aria-label="Your actions">
        {(["usage", "vote", "bookmark"] as const).map((key) => (
          <button
            key={key}
            aria-pressed={!!state?.[key]}
            disabled={busy || !state || !!error}
            onClick={() => toggle(key)}
          >
            <Icon
              name={key === "usage" ? "people" : key === "vote" ? "thumb" : "bookmark"}
              size={16}
            />
            {key === "bookmark" && state?.bookmark ? "Saved" : api.labels[key]}
          </button>
        ))}
      </div>
      {error && (
        <small role="alert">
          {error}{" "}
          <button className={css.link} onClick={() => setAttempt((x) => x + 1)}>
            Refresh
          </button>
        </small>
      )}
    </>
  );
}
