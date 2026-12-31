import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import * as api from "../notebookApi";
import type { Identity, Story } from "../notebookApi";
import { EntryForm } from "./EntryForm";
import { Collections, Contributions } from "./Collections";
import type { NotebookEntry } from "../communityApi";
import { AccountForm } from "./AccountForm";
import { Icon } from "./Icon";
import css from "./Notebook.module.css";

type Page = "menu" | "login" | "signup" | "words" | "story" | "add" | "review" | "saved";
type Props = {
  initial: string;
  changed: () => void;
  dismiss: () => void;
  search: () => void;
  browse: () => void;
  surprise: () => void;
  open: (id: string) => void;
};

function describe(e: unknown) {
  return e instanceof api.NotebookError
    ? e.message
    : "Could not reach Wordlings. Please try again.";
}

export function Notebook({ initial, changed, dismiss, search, browse, surprise, open }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const [account, setAccount] = useState<Identity>();
  const [target, setTarget] = useState(initial === "menu" || initial === "login" ? "" : initial);
  const [page, setPage] = useState<Page>("menu");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [addAfterLogin, setAddAfterLogin] = useState(false);
  const [entryDirty, setEntryDirty] = useState(false);
  const [reload, setReload] = useState(0);

  const [discard, setDiscard] = useState(false);
  const [afterDiscard, setAfterDiscard] = useState<"close" | "words">("close");
  const [item, setItem] = useState<Story>();
  const [draft, setDraft] = useState("");
  const dirty = entryDirty || draft !== (item?.story ?? "");
  const [deleting, setDeleting] = useState(false);
  const [words, setWords] = useState<NotebookEntry[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [reading, setReading] = useState(true);
  const [more, setMore] = useState(false);
  const request = useRef<AbortController | null>(null);

  useLayoutEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => modal.close();
  }, []);
  useEffect(() => {
    // Other tabs only receive a change notification. The notebook lives in memory.
    const clear = () => dismiss();
    if (typeof BroadcastChannel !== "undefined") {
      channel.current = new BroadcastChannel("wordlings-session");
      channel.current.onmessage = clear;
    }
    window.addEventListener("pagehide", clear);
    window.addEventListener("popstate", clear);
    return () => {
      channel.current?.close();
      channel.current = null;
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("popstate", clear);
    };
  }, [dismiss]);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api
      .identity(controller.signal)
      .then((info) => {
        if (controller.signal.aborted) return;
        setAccount(info);
        if (initial === "login") setPage(info.user ? "menu" : "login");
        else if (initial !== "menu") setPage(info.user ? "story" : "login");
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(describe(e));
      });
    return () => controller.abort();
  }, [initial, reload]);

  function go(next: Page) {
    setEntryDirty(false);
    setError("");
    setNotice("");
    setDeleting(false);
    setDiscard(false);
    setItem(undefined);
    setDraft("");
    setWords([]);
    setCursor(null);
    setReading(true);
    setMore(false);
    setPage(next);
  }
  function leave(next: "close" | "words") {
    if (busy) return;
    if (dirty) {
      if (entryDirty) dialog.current?.scrollTo(0, 0);
      setDiscard(true);
      setAfterDiscard(next);
      return;
    }
    if (next === "close") dismiss();
    else go("words");
  }
  function handleError(e: unknown) {
    if (
      e instanceof api.NotebookError &&
      (e.status === 400 || (e.status === 401 && page !== "login"))
    ) {
      // A rotated session must never inherit a previous writer's draft.
      dismiss();
      return;
    }
    setError(describe(e));
  }
  useEffect(() => {
    dialog.current?.scrollTo(0, 0);
    dialog.current?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
    if (page !== "story" && page !== "words") return;
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    async function load() {
      try {
        if (page === "story") {
          const story = await api.read(target, signal);
          if (!signal.aborted) {
            setItem(story);
            setDraft(story.story ?? "");
          }
        } else {
          const data = await api.list(signal);
          if (!signal.aborted) {
            setWords(data.items);
            setCursor(data.next_cursor);
          }
        }
      } catch (e) {
        if (!signal.aborted) handleError(e);
      } finally {
        if (!signal.aborted) setReading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [page, target]);

  async function moreWords() {
    const signal = request.current?.signal;
    if (!cursor || !signal) return;
    setMore(true);
    setError("");
    try {
      const data = await api.list(signal, cursor);
      if (!signal.aborted) {
        setWords((old) => [...old, ...data.items]);
        setCursor(data.next_cursor);
      }
    } catch (e) {
      if (!signal.aborted) handleError(e);
    } finally {
      if (!signal.aborted) setMore(false);
    }
  }
  async function signIn(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || !account || (page !== "login" && page !== "signup")) return;
    const data = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const info = await api.authenticate(page, account.csrf_token, {
        username: String(data.get("username")).trim(),
        password: String(data.get("password")),
      });
      channel.current?.postMessage("changed");
      setAccount(info);
      if (addAfterLogin) {
        setAddAfterLogin(false);
        go("add");
      } else if (initial === "login") dismiss();
      else if (target) go("story");
      else {
        go("menu");
        setNotice("Signed in as " + info.user?.username + ".");
      }
    } catch (e) {
      handleError(e);
    } finally {
      setBusy(false);
    }
  }
  async function signOut() {
    if (!account || busy) return;
    setBusy(true);
    setError("");
    try {
      const guest = await api.logout(account.csrf_token);
      channel.current?.postMessage("changed");
      setTarget("");
      setAccount(guest);
      go("menu");
      setNotice("You’re signed out.");
    } catch (e) {
      handleError(e);
    } finally {
      setBusy(false);
    }
  }
  async function update(remove = false) {
    if (!item || !account || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (remove) {
        await api.remove(target, account.csrf_token);
        go("words");
        setNotice("Your story was deleted.");
      } else {
        const saved = await api.save(target, account.csrf_token, draft);
        setItem(saved);
        setDraft(saved.story ?? "");
        setNotice("Story saved.");
      }
    } catch (e) {
      handleError(e);
    } finally {
      setBusy(false);
    }
  }
  const signup = page === "signup";
  const openingStory = !account && initial !== "menu";
  const titles: Record<Page, string> = {
    menu: "Menu",
    login: "Sign in",
    signup: "Create account",
    words: "My words",
    saved: "Saved",
    review: "Review phrases",
    add: "Add a phrase",
    story: item?.display_text ?? (reading ? "My story" : "Archived meaning"),
  };
  const title = openingStory ? (target ? "My private story" : "Sign in") : titles[page];
  function openAndClose(id: string) {
    dismiss();
    open(id);
  }
  const user = account?.user;
  return (
    <dialog
      className={css.notebook}
      ref={dialog}
      aria-labelledby="notebookTitle"
      onCancel={(e) => {
        e.preventDefault();
        if (discard || deleting) {
          setDiscard(false);
          setDeleting(false);
        } else leave("close");
      }}
    >
      <div className="pad">
        <div className="smallrow">
          <span className="tag">
            {page === "story" || page === "words" ? (
              <>
                <Icon name="lock" size={15} />
                Only you · {user?.username}
              </>
            ) : (
              "Wordlings"
            )}
          </span>
          <button
            className="icon"
            aria-label="Close"
            disabled={busy}
            onClick={() => leave("close")}
          >
            <Icon name="close" />
          </button>
        </div>
        <h2 tabIndex={-1} id="notebookTitle">
          {title}
        </h2>
        {openingStory &&
          (error ? (
            <button className={css.link} onClick={() => setReload((n) => n + 1)}>
              Retry
            </button>
          ) : (
            <p role="status">Checking account…</p>
          ))}
        {!openingStory && page === "menu" && (
          <>
            {user && (
              <p className={css.byline}>
                Signed in as <strong>{user.username}</strong>
              </p>
            )}
            <button
              className="navitem"
              onClick={() => {
                dismiss();
                search();
              }}
            >
              <Icon name="search" />
              New search
            </button>
            <button
              className="navitem"
              onClick={() => {
                dismiss();
                browse();
              }}
            >
              <Icon name="list" />
              All phrases
            </button>
            <button
              className="navitem"
              onClick={() => {
                dismiss();
                surprise();
              }}
            >
              <Icon name="star" />
              Surprise me
            </button>
            {account && (
              <button
                className="navitem"
                onClick={() => {
                  if (user) go("add");
                  else {
                    setAddAfterLogin(true);
                    go("login");
                  }
                }}
              >
                <Icon name="add" /> Add a phrase
              </button>
            )}
            {user && (
              <button className="navitem" onClick={() => go("saved")}>
                <Icon name="bookmark" />
                Saved
              </button>
            )}
            {user?.role === "moderator" && (
              <button className="navitem" onClick={() => go("review")}>
                <Icon name="check" />
                Review phrases
              </button>
            )}
            {user && (
              <button className="navitem" onClick={() => go("words")}>
                <Icon name="lock" />
                My words
              </button>
            )}
            {account ? (
              user ? (
                <button className={css.link} disabled={busy} onClick={signOut}>
                  Sign out
                </button>
              ) : (
                <div className={css.actions}>
                  <button className="dark" onClick={() => go("login")}>
                    Sign in
                  </button>
                  <button className={css.link} onClick={() => go("signup")}>
                    Create account
                  </button>
                </div>
              )
            ) : error ? (
              <button className={css.link} onClick={() => setReload((x) => x + 1)}>
                Retry
              </button>
            ) : (
              <p role="status">Checking account…</p>
            )}
            {!user && (
              <p className="fineprint">
                Sign in to contribute a phrase, save a favorite or keep a private story.
              </p>
            )}
          </>
        )}
        {(page === "login" || page === "signup") && (
          <AccountForm
            signup={signup}
            target={target}
            busy={busy}
            signIn={signIn}
            switchMode={() => go(signup ? "login" : "signup")}
          />
        )}
        {page === "add" && user && account && (
          <>
            {discard && (
              <div className={css.confirm} role="alert">
                <strong>Discard this draft?</strong>
                <div className={css.actions}>
                  <button className="border" onClick={() => setDiscard(false)}>
                    Keep editing
                  </button>
                  <button className={css.danger} onClick={dismiss}>
                    Discard changes
                  </button>
                </div>
              </div>
            )}
            <div hidden={discard}>
              <EntryForm
                username={user.username}
                csrf={account.csrf_token}
                busy={busy}
                setBusy={setBusy}
                setDirty={setEntryDirty}
                open={openAndClose}
                done={() => {
                  go("words");
                  setNotice("Submitted for review. Only you can see your private story.");
                }}
              />
            </div>
          </>
        )}
        {(page === "saved" || page === "review") && user && account && (
          <Collections
            mode={page}
            csrf={account.csrf_token}
            open={openAndClose}
            menu={() => go("menu")}
            changed={changed}
          />
        )}
        {page === "words" && (
          <>
            {reading ? (
              <p role="status">Opening your notebook…</p>
            ) : (
              <>
                {!words.length && !error && (
                  <p>
                    You have no stories yet. Open a meaning and choose “My private story” to write
                    one.
                  </p>
                )}
                {words.map((row) => (
                  <button
                    className={css.word}
                    key={row.definition_id}
                    onClick={() => {
                      setTarget(row.definition_id);
                      go("story");
                    }}
                  >
                    <strong>{row.display_text ?? "Archived meaning"}</strong>
                    {row.body && <small>{row.body}</small>}
                    <Contributions row={row} />
                    {row.feedback && (
                      <small>
                        <strong>Reviewer feedback</strong> · {row.feedback}
                      </small>
                    )}
                    {row.story && <span>{row.story}</span>}
                  </button>
                ))}
                {cursor && (
                  <button className={css.link} disabled={more} onClick={moreWords}>
                    More stories
                  </button>
                )}
              </>
            )}
            <div className={css.actions}>
              <button
                className="border"
                onClick={() => {
                  setTarget("");
                  go("menu");
                }}
              >
                Menu
              </button>
              <button className={css.link} disabled={busy} onClick={signOut}>
                Sign out
              </button>
            </div>
          </>
        )}
        {page === "story" && (
          <>
            {reading ? (
              <p role="status">Opening your story…</p>
            ) : (
              item && (
                <>
                  <p>
                    {item.body ?? "This meaning is no longer public. Your story is still yours."}
                  </p>
                  {item.status === "pending" && <p className={css.notice}>Pending review</p>}
                  {item.feedback && (
                    <p className={css.error}>
                      <strong>Reviewer feedback</strong> · {item.feedback}
                    </p>
                  )}
                  <div className={css.form}>
                    <label>
                      My private story
                      <textarea
                        rows={5}
                        maxLength={1500}
                        value={draft}
                        autoComplete="off"
                        spellCheck={false}
                        disabled={busy || deleting || discard}
                        onChange={(e) => {
                          setDraft(e.target.value);
                          setNotice("");
                          setError("");
                        }}
                        placeholder="Who says it? What happened the first time?"
                      />
                    </label>
                    <small className={css.counter}>
                      {notice && <strong role="status">{notice}</strong>}
                      <span>{draft.length} / 1500</span>
                    </small>
                  </div>
                  {discard || deleting ? (
                    <div className={css.confirm}>
                      <strong>
                        {discard
                          ? "Discard your unsaved changes?"
                          : "Delete your story permanently?"}
                      </strong>
                      <div className={css.actions}>
                        <button
                          className="border"
                          disabled={busy}
                          onClick={() => {
                            setDeleting(false);
                            setDiscard(false);
                          }}
                        >
                          Keep editing
                        </button>
                        <button
                          className={css.danger}
                          disabled={busy}
                          onClick={() =>
                            discard
                              ? afterDiscard === "close"
                                ? dismiss()
                                : go("words")
                              : update(true)
                          }
                        >
                          {discard ? "Discard changes" : "Confirm delete"}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className={css.actions}>
                        <button
                          className="dark"
                          onClick={() => update()}
                          disabled={busy || !draft.trim() || !dirty}
                        >
                          {busy ? "Saving…" : "Save story"}
                        </button>
                        {item.story && (
                          <button
                            className={css.danger}
                            onClick={() => setDeleting(true)}
                            disabled={busy}
                          >
                            Delete story
                          </button>
                        )}
                      </div>
                      <div className={css.footer}>
                        <button className={css.link} onClick={() => leave("words")}>
                          My words
                        </button>
                        {item.status === "approved" && !dirty && (
                          <button
                            className={css.link}
                            onClick={() => {
                              dismiss();
                              open(target);
                            }}
                          >
                            Open meaning <Icon name="arrow" size={16} />
                          </button>
                        )}
                      </div>
                    </>
                  )}
                </>
              )
            )}
          </>
        )}
        {error && (
          <p className={css.error} role="alert">
            {error}
          </p>
        )}
        {notice && page !== "story" && (
          <p className={css.notice} role="status">
            {notice}
          </p>
        )}
      </div>
    </dialog>
  );
}
