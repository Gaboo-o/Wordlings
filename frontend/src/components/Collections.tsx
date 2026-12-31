import { useEffect, useRef, useState } from "react";
import * as api from "../communityApi";

import { Icon } from "./Icon";
import css from "./Community.module.css";

type Props = {
  mode: "saved" | "review";
  csrf: string;
  open: (id: string) => void;
  menu: () => void;
  changed: () => void;
};
export function Collections({ mode, csrf, open, menu, changed }: Props) {
  const review = mode === "review";
  const [rows, setRows] = useState<api.ReviewItem[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [active, setActive] = useState("");
  const [reject, setReject] = useState("");
  const [reason, setReason] = useState("");
  const [reload, setReload] = useState(0);
  const request = useRef<AbortController | null>(null);
  async function load(signal: AbortSignal, after?: string) {
    setLoading(true);
    setError("");
    try {
      const batch = await (review ? api.pending : api.bookmarks)(signal, after);
      if (signal.aborted) return;
      setRows((prev) => (after ? [...prev, ...batch.items] : batch.items));
      setCursor(batch.next_cursor);
    } catch {
      if (!signal.aborted) setError("Could not open this page. Please retry.");
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }
  useEffect(() => {
    const controller = new AbortController();
    request.current = controller;
    void load(controller.signal);
    return () => controller.abort();
  }, [mode, reload]);
  async function act(row: api.ReviewItem, approve: boolean) {
    const id = row.definition_id;
    setError("");
    setNotice("");
    setActive(id);
    try {
      if (review)
        await api.review(
          id,
          { decision: approve ? "approve" : "reject", reason: approve ? "" : reason.trim() },
          csrf,
        );
      else await api.mark(id, "bookmark", false, csrf);
      setRows((old) => old.filter((x) => x.definition_id !== id));
      setReject("");
      setReason("");
      setNotice(
        review
          ? approve
            ? "Approved. This meaning is public."
            : "Rejected. Feedback sent to My words."
          : "Removed from Saved.",
      );
      changed();
      if (cursor && rows.length === 1) setReload((n) => n + 1);
      else if (!review && id === cursor) {
        // The bookmarks query looks up the cursor's timestamp in the saved rows.
        // After deleting that row, continue from the last bookmark still visible.
        setCursor(rows[rows.length - 2].definition_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Please try again.");
    } finally {
      setActive("");
    }
  }
  return (
    <>
      <p>
        {review
          ? "Review each proposed meaning. Private stories stay with their writers."
          : "These bookmarks are private. Saving a phrase leaves its usage count unchanged."}
      </p>
      {notice && (
        <p role="status" className={css.notice}>
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className={css.error}>
          {error}{" "}
          <button className={css.link} onClick={() => setReload((n) => n + 1)}>
            Refresh
          </button>
        </p>
      )}
      {!loading && !rows.length && !error && (
        <p className={css.empty}>{review ? "All caught up." : "No saved phrases yet."}</p>
      )}
      {rows.map((row) => (
        <section key={row.definition_id} className={css.card} aria-label={row.display_text}>
          <span className="tag">{api.languageName(row.language_tag)}</span>
          <h3>{row.display_text}</h3>
          <p>{row.body}</p>
          {review && row.examples.map((x) => <blockquote key={x}>“{x}”</blockquote>)}
          {review ? (
            reject === row.definition_id ? (
              <div className={css.form}>
                <label>
                  Reason for rejection
                  <textarea
                    rows={2}
                    maxLength={400}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="What should the writer change?"
                  />
                </label>
                <div className={css.bar}>
                  <button className="border" disabled={!!active} onClick={() => setReject("")}>
                    Cancel
                  </button>
                  <button
                    className={css.reject}
                    disabled={!!active || !reason.trim()}
                    onClick={() => act(row, false)}
                  >
                    Confirm rejection
                  </button>
                </div>
              </div>
            ) : (
              <div className={css.bar}>
                <button
                  className={css.reject}
                  disabled={!!active}
                  onClick={() => {
                    setReject(row.definition_id);
                    setReason("");
                  }}
                >
                  Reject
                </button>
                <button className="dark" disabled={!!active} onClick={() => act(row, true)}>
                  Approve
                </button>
              </div>
            )
          ) : (
            <div className={css.bar}>
              <button className={css.link} onClick={() => open(row.definition_id)}>
                Open meaning <Icon name="arrow" size={16} />
              </button>
              <button
                className={css.reject}
                disabled={!!active || loading}
                onClick={() => act(row, false)}
              >
                Remove
              </button>
            </div>
          )}
        </section>
      ))}
      <div className={css.bar}>
        <button className="border" onClick={menu}>
          Menu
        </button>
        {loading ? (
          <small role="status">Loading…</small>
        ) : (
          cursor && (
            <button
              className={css.link}
              disabled={!!active}
              onClick={() => request.current && load(request.current.signal, cursor)}
            >
              Show more
            </button>
          )
        )}
      </div>
    </>
  );
}

export function Contributions({ row }: { row: api.NotebookEntry }) {
  const labels: string[] = [];
  if (row.status === "archived") labels.push("Archived");
  else if (row.submitted)
    labels.push(
      row.status === "approved"
        ? "Published"
        : row.status === "pending"
          ? "Pending review"
          : "Rejected",
    );
  if (row.used) labels.push("We say this too");
  if (row.story) labels.push("Private story");
  return (
    <span className={css.badges}>
      {labels.map((x) => (
        <b key={x}>{x}</b>
      ))}
    </span>
  );
}
