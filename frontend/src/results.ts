import type { Meaning } from "./api";

export function mergeMeanings(...groups: Meaning[][]): Meaning[] {
  const seen = new Set<string>();
  return groups.flat().filter((row) => {
    if (seen.has(row.definition_id)) return false;
    seen.add(row.definition_id);
    return true;
  });
}

export function mapEntries(selected: Meaning, matches: Meaning[], suggestions: Meaning[]) {
  return mergeMeanings([selected], matches, suggestions).slice(0, 7);
}

export function distinguish(row: Meaning, rows: Meaning[]) {
  const same = rows.filter((item) => item.term_id === row.term_id);
  if (same.length < 2) return row.display_text;
  const index = same.findIndex((item) => item.definition_id === row.definition_id);
  return (
    row.display_text + " " + (["¹", "²", "³", "⁴", "⁵", "⁶", "⁷"][index] ?? "(" + (index + 1) + ")")
  );
}
