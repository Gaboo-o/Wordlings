import type { Meaning } from "./api";

export function mergeMeanings(...groups: Meaning[][]): Meaning[] {
  const seen = new Set<string>();
  return groups.flat().filter((row) => {
    if (seen.has(row.definition_id)) return false;
    seen.add(row.definition_id);
    return true;
  });
}

export function distinguish(row: Meaning, rows: Meaning[]) {
  const same = rows.filter((item) => item.term_id === row.term_id);
  if (same.length < 2) return row.display_text;
  const index = same.findIndex((item) => item.definition_id === row.definition_id);
  return (
    row.display_text + " " + (["¹", "²", "³", "⁴", "⁵", "⁶", "⁷"][index] ?? "(" + (index + 1) + ")")
  );
}

// Rank using the current center's neighbors. Neither a popularity count nor the
// initial search score measures how close two different satellites are.
export function mapEntries(
  selected: Meaning,
  matches: Meaning[],
  extras: Meaning[],
  neighbors: Meaning[] = [],
) {
  const scores = new Map(
    neighbors.flatMap((x) =>
      x.similarity === undefined ? [] : [[x.definition_id, x.similarity] as const],
    ),
  );
  const others = mergeMeanings(matches, extras).filter(
    (row) => row.definition_id !== selected.definition_id,
  );
  others.sort((a, b) => (scores.get(b.definition_id) ?? -1) - (scores.get(a.definition_id) ?? -1));
  return [selected, ...others.slice(0, 6)];
}
