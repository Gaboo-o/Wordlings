import { useState, type FormEvent } from "react";
import * as api from "../communityApi";
import type { Meaning } from "../api";
import { Icon } from "./Icon";
import css from "./Community.module.css";

type Props = {
  username: string;
  csrf: string;
  busy: boolean;
  setBusy: (value: boolean) => void;
  setDirty: (value: boolean) => void;
  done: () => void;
  open: (id: string) => void;
};

const blank: api.Submission = {
  display_text: "",
  body: "",
  example: "",
  story: "",
  language_tag: "en",
};

export function EntryForm({ username, csrf, busy, setBusy, setDirty, done, open }: Props) {
  const [form, setForm] = useState(blank);
  const [preview, setPreview] = useState(false);
  const [matches, setMatches] = useState<Meaning[]>([]);
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState<Meaning>();
  const [custom, setCustom] = useState(false);
  function field(name: keyof api.Submission) {
    return {
      value: form[name],
      onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
        setForm({ ...form, [name]: event.target.value });
        setDirty(true);
        setError("");
      },
    };
  }
  function scrollTop() {
    document.querySelector("dialog")?.scrollTo(0, 0);
  }
  const same = (value: string) => value.trim().replace(/\s+/g, " ").toLowerCase();
  const duplicate = matches.some((row) => same(row.body) === same(form.body));
  async function check(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const found = await api.matches(form.display_text.trim(), form.language_tag);
      setMatches(found);
      setPreview(true);
      scrollTop();
    } catch {
      setError("Could not check that spelling. Check the language and try again.");
    } finally {
      setBusy(false);
    }
  }
  async function send() {
    setBusy(true);
    setError("");
    try {
      await api.submit(form, csrf);
      setDirty(false);
      done();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {!preview ? (
        <form className={css.form} onSubmit={check}>
          <label>
            Word or phrase
            <input
              required
              maxLength={90}
              autoComplete="off"
              placeholder="Kitchen intermission"
              {...field("display_text")}
            />
          </label>
          <label>
            Language
            <select
              value={custom ? "custom" : form.language_tag}
              onChange={(e) => {
                const tag = e.target.value;
                setCustom(tag === "custom");
                setForm({ ...form, language_tag: tag === "custom" ? "" : tag });
              }}
            >
              {Object.entries(api.languages).map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
              <option value="custom">Another language…</option>
            </select>
          </label>
          {custom && (
            <label>
              Language code
              <input
                {...field("language_tag")}
                maxLength={35}
                placeholder="e.g. nl or pt-BR"
                pattern="[A-Za-z]{2,8}(-[a-zA-Z0-9]{1,8})*"
                required
              />
            </label>
          )}
          <label>
            Meaning
            <textarea
              required
              rows={2}
              maxLength={500}
              placeholder="A movie break when everyone heads for snacks."
              {...field("body")}
            />
          </label>
          <label>
            Example (optional)
            <input
              maxLength={400}
              placeholder="Time for a kitchen intermission!"
              {...field("example")}
            />
          </label>
          <div className={css.private}>
            <label>
              <span>
                <Icon name="lock" size={16} /> Private story (optional)
              </span>
              <textarea
                maxLength={1500}
                rows={2}
                spellCheck={false}
                autoComplete="off"
                {...field("story")}
                placeholder="How did your family start saying it?"
              />
            </label>
            <small>Only you can see this in My words. Reviewers won’t see it.</small>
          </div>
          <button
            className="dark"
            disabled={busy || !form.display_text.trim() || !form.body.trim()}
          >
            {busy ? "Checking…" : "Preview phrase"} <Icon name="arrow" size={17} />
          </button>
        </form>
      ) : (
        <>
          <div className={css.preview}>
            <span className="tag">
              <Icon name="globe" size={16} /> Public preview · {api.languageName(form.language_tag)}
            </span>
            <h3>{form.display_text.trim()}</h3>
            <p>{form.body.trim()}</p>
            {form.example.trim() && <blockquote>“{form.example.trim()}”</blockquote>}
            <small>Added by {username}</small>
          </div>
          {matches.length > 0 && (
            <div className={css.matches}>
              <strong>Already in the dictionary</strong>
              <p>
                {duplicate
                  ? "This meaning already exists. Open it to add your own private story."
                  : "Open an existing meaning, or submit yours if it’s different."}
              </p>
              {matches.map((row) => (
                <button key={row.definition_id} onClick={() => setLeaving(row)}>
                  {row.body}
                  <Icon name="arrow" size={18} />
                </button>
              ))}
            </div>
          )}
          {leaving ? (
            <div className={css.panel}>
              <strong>Discard this draft and open that meaning?</strong>
              <div className={css.bar}>
                <button className="border" onClick={() => setLeaving(undefined)}>
                  Keep draft
                </button>
                <button className="dark" onClick={() => open(leaving.definition_id)}>
                  Discard and open
                </button>
              </div>
            </div>
          ) : (
            <>
              <p className={css.caption}>
                A moderator will review the public wording before it appears in search.
              </p>
              <div className={css.bar}>
                <button
                  className="border"
                  disabled={busy}
                  onClick={() => {
                    setPreview(false);
                    setError("");
                    scrollTop();
                  }}
                >
                  Edit
                </button>
                <button className="dark" disabled={busy || duplicate} onClick={send}>
                  {busy ? "Submitting…" : "Submit for review"}
                </button>
              </div>
            </>
          )}
        </>
      )}
      {error && (
        <p role="alert" className={css.error}>
          {error}
        </p>
      )}
    </>
  );
}
