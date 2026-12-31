import { useCallback, useEffect, useState, useRef } from "react";
import { useMatch, useNavigate, useLocation } from "react-router-dom";
import { discover, type Label } from "./api";
import { Icon } from "./components/Icon";
import { Results } from "./components/Results";
import { Meteors } from "./components/Meteors";
import { useDescription, noteFor } from "./useDescription";
import { SearchMethod } from "./components/SearchMethod";
import { Sketchboard } from "./components/Sketchboard";
import { refresh } from "./communityApi";
import { Notebook } from "./components/Notebook";

export function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const home = location.pathname === "/";
  const directId = useMatch("/meaning/:id")?.params.id?.toLowerCase();
  const lookup = useDescription();
  const query = lookup.requested
    ? (lookup.result?.description ?? "")
    : (new URLSearchParams(location.search).get("q") ?? "");
  const [draft, setDraft] = useState(query);
  const [labels, setLabels] = useState<Label[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [paused, setPaused] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [menu, setMenu] = useState<string | null>(null);
  const dismiss = useCallback(() => {
    setMenu(null);
    refresh();
  }, []);
  const [view, setView] = useState<"map" | "list">("map");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setDraft(query);
    window.scrollTo(0, 0);
    document.title = lookup.requested
      ? "Meaning search · Wordlings"
      : (query ? query + " · " : "") + "Wordlings";
  }, [location.key, query, lookup.requested]);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    discover(controller.signal)
      .then(setLabels)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [attempt]);
  useEffect(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    const change = () => setPaused(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  useEffect(() => {
    function keypress(e: KeyboardEvent) {
      if (menu !== null) return;
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && e.target !== input.current) {
        e.preventDefault();
        input.current?.focus();
      }
      if (e.key === "Escape") {
        if (!home) navigate("/");
        else {
          lookup.select(false);
          setDraft("");
          input.current?.blur();
        }
      }
    }
    window.addEventListener("keydown", keypress);
    return () => window.removeEventListener("keydown", keypress);
  }, [navigate, home, menu, lookup.select]);

  function open(id: string) {
    navigate("/meaning/" + id);
  }
  function surprise() {
    const candidates = labels.filter((x) => x.definition_id !== directId);
    if (candidates.length)
      open(candidates[Math.floor(Math.random() * candidates.length)].definition_id);
    else navigate("/search");
  }
  function clear() {
    lookup.select(false);
    setDraft("");
    if (!home) navigate("/");
    input.current?.focus();
  }

  return (
    <>
      <Sketchboard home={home} paused={paused || menu !== null} />
      <button
        id="menu"
        className="flip menu"
        aria-label="Open menu"
        aria-haspopup="dialog"
        onClick={() => {
          setMenu("menu");
        }}
      >
        <Icon name="menu" size={28} />
      </button>
      <main>
        <div id="mast">
          {!home && (
            <button
              id="back"
              className="flip"
              aria-label="Back to the sketch board"
              onClick={clear}
            >
              <Icon name="arrow" size={28} />
            </button>
          )}
          <button id="wordmark" onClick={clear} aria-label="Wordlings home" disabled={home} />
          <div className="searchSlot">
            <div className="searchWrap">
              <form
                role="search"
                id="find"
                onSubmit={(e) => {
                  e.preventDefault();
                  const q = draft.trim();
                  if (!q) {
                    clear();
                    return;
                  }
                  input.current?.blur();
                  if (lookup.active) {
                    void lookup.submit(q);
                    return;
                  }
                  navigate("/search?" + new URLSearchParams({ q }));
                }}
              >
                <span id="glass">
                  <Icon name="search" size={22} />
                </span>
                <input
                  id="q"
                  ref={input}
                  value={draft}
                  readOnly={lookup.busy}
                  aria-describedby={lookup.active ? "privacy-hint" : undefined}
                  onChange={(e) => setDraft(e.target.value)}
                  maxLength={200}
                  autoComplete="off"
                  spellCheck={false}
                  placeholder={
                    lookup.active
                      ? innerWidth < 460
                        ? "Describe it…"
                        : "Describe a moment, like taking forever to say goodbye…"
                      : innerWidth < 460
                        ? "Search phrases…"
                        : "Search a word, phrase or meaning…"
                  }
                  aria-label={
                    lookup.active ? "Describe a meaning" : "Search words, phrases or meanings"
                  }
                  enterKeyHint="search"
                />
                {draft && (
                  <button type="button" id="clear" aria-label="Clear search" onClick={clear}>
                    <Icon name="close" />
                  </button>
                )}
                <button id="go" disabled={lookup.busy} className="flip" aria-label="Search">
                  <Icon name="arrow" size={32} />
                </button>
              </form>
            </div>
            <SearchMethod lookup={lookup} focus={() => input.current?.focus()} />
            {lookup.busy && (
              <p className="search-status" role="status">
                Looking for similar meanings…
              </p>
            )}
          </div>
        </div>
        {home ? (
          <>
            {labels.length > 0 && (
              <Meteors
                method={lookup.active ? "meaning" : lookup.provider}
                labels={labels}
                paused={paused || menu !== null}
                open={open}
              />
            )}
            {failed && (
              <div className="retry" role="alert">
                Cannot load phrases. <button onClick={() => setAttempt((n) => n + 1)}>Retry</button>
              </div>
            )}
            <div id="corners">
              <button
                className="flip"
                id="pause"
                onClick={() => setPaused(!paused)}
                aria-pressed={paused}
              >
                <Icon name={paused ? "play" : "pause"} />
                {paused ? "Play" : "Pause"}
              </button>
              <button className="flip" id="launch" onClick={surprise}>
                <span />
                <b>Surprise me</b>
              </button>
            </div>
          </>
        ) : (
          <div id="reading">
            {lookup.requested && !lookup.result ? (
              <div className="blank" role="status">
                <h2>Describe it again</h2>
                <p>Descriptions aren’t saved in links. Enter a new search above.</p>
                <button className="border" onClick={clear}>
                  New search
                </button>
              </div>
            ) : (
              <>
                {lookup.result?.answer.mode === "words" && (
                  <div className="search-note fallback" role="status">
                    {noteFor(lookup.result.answer)}
                  </div>
                )}
                <Results
                  answer={lookup.result?.answer}
                  key={location.key}
                  query={query}
                  directId={directId}
                  view={view}
                  changeView={setView}
                  random={surprise}
                  clear={clear}
                  story={setMenu}
                />
              </>
            )}
          </div>
        )}
      </main>
      {menu !== null && (
        <Notebook
          initial={menu}
          changed={() => setAttempt((n) => n + 1)}
          dismiss={dismiss}
          search={clear}
          open={open}
          surprise={surprise}
          browse={() => {
            setView("list");
            navigate("/search");
          }}
        />
      )}
    </>
  );
}
