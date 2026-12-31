import type { useDescription } from "../useDescription";
import { Icon } from "./Icon";

export function SearchMethod({
  lookup,
  focus,
}: {
  lookup: ReturnType<typeof useDescription>;
  focus: () => void;
}) {
  if (lookup.provider === "off") return null;
  return (
    <div className="search-method">
      <div role="group" aria-label="Search method" className="method-tabs">
        {[false, true].map((on) => (
          <button
            key={String(on)}
            type="button"
            aria-pressed={lookup.active === on}
            onClick={() => {
              lookup.select(on);
              focus();
            }}
          >
            {on && <Icon name="star" size={16} />}
            {on ? "Meaning" : "Words"}
          </button>
        ))}
      </div>
      {lookup.active && (
        <p id="privacy-hint">
          {lookup.provider === "local"
            ? "Local AI · Your description stays on this server."
            : "Search sends your description to Cloudflare AI. Leave out private details."}
        </p>
      )}
      {lookup.error && <p role="alert">{lookup.error}</p>}
    </div>
  );
}
