import { describe, expect, it } from "vitest";
import type { Meaning } from "./api";
import { distinguish, mapEntries, mergeMeanings } from "./results";

function entry(id: number, term = id): Meaning {
  return {
    definition_id: String(id),
    term_id: String(term),
    display_text: "Phrase " + term,
    body: "Meaning " + id,
    contributor: "Maya",
    language_tag: "en",
    examples: [],
    usage_count: 5,
    helpful_count: 2,
  };
}

describe("Phrase results", () => {
  const first = entry(1),
    second = entry(2, 1),
    third = entry(3);
  it("merges overlapping pages without merging different definitions of a term", () => {
    expect(mergeMeanings([first, second], [entry(1), third])).toEqual([first, second, third]);
  });
  it("keeps the selected satellite in the center and prioritizes matches", () => {
    expect(mapEntries(third, [first, second], [third, first])).toEqual([third, first, second]);
  });
  it("limits the galaxy to the available slots, even when the selected meaning is on a later page", () => {
    const rows = Array.from({ length: 14 }, (_, i) => entry(i));
    const result = mapEntries(rows[13], rows, [entry(17)]);
    expect(result).toEqual([rows[13], ...rows.slice(0, 6)]);
  });
  it("labels sibling meanings consistently after recentering", () => {
    const rows = [first, second, third];
    expect(distinguish(second, rows)).toBe("Phrase 1 ²");
    expect(distinguish(first, rows)).toBe("Phrase 1 ¹");
    expect(distinguish(third, rows)).toBe("Phrase 3");
  });
});

it("reorders satellites using the center, without changing the list or losing sibling meanings", () => {
  const a = entry(1),
    b = entry(2, 1),
    c = entry(3),
    d = entry(4);
  const matches = [a, b, c];
  expect(
    mapEntries(
      a,
      matches,
      [d],
      [
        { ...c, similarity: 0.8 },
        { ...d, similarity: 0.6 },
      ],
    ),
  ).toEqual([a, c, d, b]);
  expect(matches).toEqual([a, b, c]);
});
