import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { useNavigate } from "react-router-dom";
import * as api from "../api";
import type { Meaning } from "../api";
import { distinguish, mapEntries, mergeMeanings } from "../results";
import { Icon } from "./Icon";
import { MeaningActions, type UpdateCounts } from "./MeaningActions";
import { languageName } from "../communityApi";
import styles from "./Results.module.css";

type Props = {
  query: string;
  answer?: import("../useDescription").Answer;
  directId?: string;
  view: "map" | "list";
  changeView: (mode: "map" | "list") => void;
  random: () => void;
  clear: () => void;
  story: (id: string) => void;
};

type Collection = {
  selected: Meaning;
  matches: Meaning[];
  extras: Meaning[];
  neighbors: Meaning[];
  pick: (row: Meaning) => void;
};

const locations = [
  [50, 42],
  [26, 21],
  [74, 22],
  [52, 5],
  [16, 61],
  [84, 62],
  [47, 83],
];
const art = ["saturn", "mint", "red", "star", "rocket", "moon", "star"];
const tilt = [-3, 4, -4, 3, 2, -3, 3];

function Galaxy({ selected, matches, extras, neighbors, pick }: Collection) {
  const rows = mapEntries(selected, matches, extras, neighbors);
  const points = rows.map((row, i) => {
    const score = neighbors.find((n) => n.definition_id === row.definition_id)?.similarity;
    // For a small set, distribute neighbors around the entire orbit.
    const slots: Record<number, number[]> = {
      2: [0, 1],
      3: [0, 1, 5],
      4: [0, 1, 2, 6],
      5: [0, 1, 2, 4, 5],
      6: [0, 1, 2, 4, 5, 6],
    };
    const [x, y] = locations[slots[rows.length]?.[i] ?? i];
    // Pull the strongest connections in and leave room for paper labels.
    const radius = score === undefined ? 1 : Math.max(0.86, 1.12 - 0.34 * score);
    return [50 + (x - 50) * radius, 42 + (y - 42) * radius];
  });
  return (
    <div className="stage">
      <svg
        className="rings"
        aria-hidden="true"
        viewBox="0 0 600 440"
        preserveAspectRatio="none"
        fill="none"
        stroke="#6c472a"
      >
        <g transform="rotate(-12 300 190)" opacity=".48">
          <ellipse cx="300" cy="190" rx="157" ry="98" strokeWidth="1.5" />
          <ellipse cx="300" cy="190" rx="222" ry="139" strokeDasharray="5 5" />
          <ellipse cx="301" cy="193" rx="272" ry="177" strokeWidth="1.3" />
        </g>
        {rows.slice(1).map((r, i) => (
          <line
            key={r.definition_id}
            x1="300"
            y1="190"
            x2={points[i + 1][0] * 6}
            y2={points[i + 1][1] * 4.4}
            opacity=".4"
            strokeDasharray="3 5"
          />
        ))}
      </svg>
      {rows.map((row, i) => {
        const name = distinguish(row, [...matches, ...extras]);
        const size = i === 0 ? 98 : 32 + Math.min(40, Math.sqrt(row.usage_count) * 4);
        const [x, y] = points[i];
        return (
          <button
            key={row.definition_id}
            className={"node" + (i === 0 ? " main" : "")}
            aria-pressed={i === 0}
            aria-label={name}
            title={name + " · " + row.usage_count + " people"}
            onClick={() => pick(row)}
            style={
              {
                "--x": x + "%",
                "--y": y + "%",
                "--dim": size + "px",
                "--img": "var(--" + art[i] + ")",
                "--slant": tilt[i] + "deg",
              } as CSSProperties
            }
          >
            <span className="badge" />
            <span className="taglet">{name}</span>
          </button>
        );
      })}
    </div>
  );
}

function List({
  selected,
  matches,
  extras,
  pick,
  more,
  loading,
}: Collection & { more?: () => void; loading: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const chosen = box.current?.querySelector<HTMLButtonElement>(".chosen");
    if (box.current && chosen) box.current.scrollTop = Math.max(0, chosen.offsetTop - 60);
  }, [selected.definition_id]);
  const item = (row: Meaning) => {
    const active = selected.definition_id === row.definition_id;
    return (
      <button
        key={row.definition_id}
        className={"item" + (active ? " chosen" : "")}
        aria-pressed={active}
        onClick={() => pick(row)}
      >
        <span className={styles.star}>
          <Icon name="star" size={18} />
        </span>
        <span className="text">
          <span className="big serif">{row.display_text}</span>
          <small>{row.body}</small>
        </span>
        <span className="row count">
          <Icon name="people" size={16} />
          {row.usage_count}
        </span>
      </button>
    );
  };
  return (
    <>
      <div className="listhead split caps">
        <span>Meanings</span>
        <span>People</span>
      </div>
      <div ref={box} className="listbox">
        {matches.map(item)}
        {more && (
          <button className={styles.more} disabled={loading} onClick={more}>
            {loading ? "Loading…" : "More phrases"}
          </button>
        )}
        {extras.length > 0 && (
          <>
            <div className="listhead split caps">Related phrases</div>
            {extras.map(item)}
          </>
        )}
      </div>
    </>
  );
}

function Paper({
  row,
  showOthers,
  update,
  story,
}: {
  story: (id: string) => void;
  row: Meaning;
  update: UpdateCounts;
  showOthers?: () => void;
}) {
  const [copy, setCopy] = useState<"ready" | "copied" | "manual">("ready");
  const url = new URL("/meaning/" + row.definition_id, location.origin).href;
  async function share() {
    try {
      await navigator.clipboard.writeText(url);
      setCopy("copied");
    } catch {
      setCopy("manual");
    }
  }
  return (
    <article aria-live="polite" className="paper" id="detail" aria-label="Selected meaning">
      <div className="smallrow">
        <span className="tag">
          <Icon name="globe" size={17} />
          {languageName(row.language_tag)} · Public
        </span>
        <button className="icon" aria-label="Copy link" title="Copy link" onClick={share}>
          <Icon name="link" />
        </button>
      </div>
      <h2>{row.display_text}</h2>
      <p className="meaning">{row.body}</p>
      {row.examples.map((sentence) => (
        <blockquote key={sentence} className="example">
          “{sentence}”
        </blockquote>
      ))}
      <div className="meta">Added by {row.contributor}</div>
      <div className="spacer" />
      <div className={styles.facts}>
        <span>
          <Icon name="people" />
          {row.usage_count === 1 ? "1 person says" : row.usage_count + " people say"} this
        </span>
        <span>{row.helpful_count} found this helpful</span>
      </div>
      <MeaningActions id={row.definition_id} login={() => story("login")} update={update} />
      <div className={styles.links}>
        {showOthers && (
          <button onClick={showOthers}>
            Another meaning <Icon name="arrow" size={17} />
          </button>
        )}
        <a href={url}>Direct link</a>
      </div>
      <button className={styles.story} onClick={() => story(row.definition_id)}>
        <Icon name="lock" size={17} /> My private story
      </button>
      {copy === "copied" && <small role="status">Link copied</small>}
      {copy === "manual" && (
        <input
          autoFocus
          className={styles.copy}
          onFocus={(e) => e.target.select()}
          aria-label="Copy this address"
          readOnly
          value={url}
        />
      )}
    </article>
  );
}

export function Results({
  query,
  answer,
  directId,
  view,
  changeView,
  clear,
  random,
  story,
}: Props) {
  const navigate = useNavigate();
  const [matches, setMatches] = useState<Meaning[]>([]);
  const [neighbors, setNeighbors] = useState<Meaning[]>([]);
  const [extras, setExtras] = useState<Meaning[]>([]);
  const [selected, setSelected] = useState<Meaning>();
  const updateCounts = useCallback<UpdateCounts>((id, { usage_count, helpful_count }) => {
    const patch = (row: Meaning) =>
      row.definition_id === id &&
      (row.usage_count !== usage_count || row.helpful_count !== helpful_count)
        ? { ...row, usage_count, helpful_count }
        : row;
    setSelected((row) => row && patch(row));
    setMatches((rows) => rows.map(patch));
    setExtras((rows) => rows.map(patch));
  }, []);
  const [cursor, setCursor] = useState<string | null>(null);
  const [pending, setPending] = useState(true);
  const [moreBusy, setMoreBusy] = useState(false);
  const [error, setError] = useState("");
  const [canRetry, setCanRetry] = useState(false);
  const [retry, setRetry] = useState(0);
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    async function load() {
      setError("");
      setPending(true);
      setMoreBusy(false);
      try {
        let rows: Meaning[],
          next: string | null = null;
        if (answer) {
          rows = answer.items;
        } else if (directId) {
          const entry = await api.meaning(directId, signal);
          const siblings = await api.term(entry.term_id, signal);
          rows = siblings;
        } else {
          const page = await api.search(query, signal);
          rows = page.items;
          next = page.next_cursor;
        }
        if (signal.aborted) return;
        const first = directId ? rows.find((r) => r.definition_id === directId) : rows[0];
        setSelected(first);
        setMatches(rows);
        setExtras([]);
        setCursor(next);
        setPending(false);
      } catch (e) {
        if (!signal.aborted) {
          setCanRetry(!(e instanceof api.ApiError) || e.status >= 500);
          setError(e instanceof api.ApiError ? e.message : "Could not reach the dictionary.");
          setPending(false);
        }
      }
    }
    void load();
    return () => controller.abort();
  }, [query, directId, retry, answer]);

  const center = selected?.definition_id;
  useEffect(() => {
    if (!center || (!query && !directId)) return;
    const controller = new AbortController();
    setNeighbors([]);
    setExtras((old) => old.filter((r) => r.definition_id === center));
    api
      .related(center, controller.signal)
      .then((near) => {
        if (controller.signal.aborted) return;
        setNeighbors(near);
        setExtras((old) => {
          const base = mergeMeanings(matches, old);
          return mergeMeanings(base, near).slice(matches.length, Math.max(7, base.length));
        });
      })
      .catch(() => {
        /* The selected definition stays readable. */
      });
    return () => controller.abort();
  }, [center, query, directId, matches.length]);

  async function more() {
    const signal = request.current?.signal;
    if (!cursor || moreBusy || !signal) return;
    setMoreBusy(true);
    setError("");
    try {
      const page = await api.search(query, signal, cursor);
      if (!signal.aborted) {
        setMatches((old) => mergeMeanings(old, page.items));
        setCursor(page.next_cursor);
      }
    } catch {
      if (!signal.aborted) setError("Could not load more phrases. Try again.");
    } finally {
      if (!signal.aborted) setMoreBusy(false);
    }
  }
  if (pending)
    return (
      <div className="blank" role="status">
        Looking up phrases…
      </div>
    );
  if (!selected)
    return (
      <div className="blank" role="status">
        <h2>{error || "No matches yet"}</h2>
        {!error && (
          <p>
            {answer?.mode === "meaning"
              ? "Try describing what someone does, or switch to Words."
              : "Try a shorter phrase or another spelling."}
          </p>
        )}
        {error && canRetry && (
          <button className="dark" onClick={() => setRetry((n) => n + 1)}>
            Retry
          </button>
        )}
        <button className="border" onClick={clear}>
          New search
        </button>
      </div>
    );
  function pick(row: Meaning) {
    if (directId && directId !== row.definition_id) {
      navigate("/meaning/" + row.definition_id);
      return;
    }
    setSelected(row);
    if (innerWidth <= 880)
      requestAnimationFrame(() =>
        document.getElementById("detail")?.scrollIntoView({ block: "nearest" }),
      );
  }
  const sibling = matches.filter((r) => r.term_id === selected.term_id);
  const alternate =
    sibling[
      (sibling.findIndex((r) => r.definition_id === selected.definition_id) + 1) % sibling.length
    ];
  const collection = { selected, matches, extras, neighbors, pick };
  const amount = matches.length;
  return (
    <>
      <div id="tools">
        <div id="lead">
          <h1>
            {directId
              ? "Phrase details"
              : query
                ? amount + (cursor ? "+" : "") + (amount === 1 ? " match" : " matches")
                : "All phrases"}
          </h1>
        </div>
        <div id="views" role="group" aria-label="Results view">
          {(["map", "list"] as const).map((id) => (
            <button
              key={id}
              className={"toggle" + (view === id ? " on" : "")}
              onClick={() => changeView(id)}
              aria-pressed={view === id}
            >
              <Icon name={id} size={18} />
              {id === "map" ? "Galaxy" : "List"}
            </button>
          ))}
        </div>
      </div>
      <div className="board">
        <section
          className={"space" + (view === "map" ? " map" : "")}
          aria-label="Phrase collection"
        >
          {view === "map" ? (
            <>
              <div className="cap">
                <span>{extras.length ? "Matches & related phrases" : "Phrase galaxy"}</span>
                <button onClick={random}>Surprise me</button>
              </div>
              <Galaxy {...collection} />
              <div className="legend">
                <span>
                  {neighbors.some((n) => n.similarity !== undefined)
                    ? "Closer = related · Size = usage"
                    : "Size shows usage"}
                </span>
                <button onClick={() => changeView("list")}>See list</button>
              </div>
            </>
          ) : (
            <List {...collection} more={cursor ? more : undefined} loading={moreBusy} />
          )}
        </section>
        <Paper
          key={selected.definition_id}
          row={selected}
          update={updateCounts}
          story={story}
          showOthers={sibling.length > 1 ? () => pick(alternate) : undefined}
        />
      </div>
      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
      <div id="notes">
        <button onClick={clear}>
          <Icon name="search" size={16} />
          New search
        </button>
        <span>Public meanings · Private stories</span>
      </div>
    </>
  );
}
