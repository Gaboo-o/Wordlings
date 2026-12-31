import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import type { Meaning } from "../src/api";

test("deleting the last bookmark on a page leaves older saves reachable", async ({ page }) => {
  const api = page.request;
  const guest = await (await api.get("/api/auth/me")).json();
  const signup = await api.post("/api/auth/signup", {
    headers: { "X-CSRFToken": guest.csrf_token },
    data: { username: "Saved_" + randomUUID().slice(0, 8), password: "A drawer of imaginary keys" },
  });
  expect(signup.status()).toBe(201);
  const member = await signup.json();
  const entries: Meaning[] = [];
  const { items } = await (await api.get("/api/terms")).json();
  for (const row of items) {
    if (entries.some((other) => other.display_text === row.display_text)) continue;
    const saved = await api.put("/api/definitions/" + row.definition_id + "/bookmark", {
      headers: { "X-CSRFToken": member.csrf_token },
    });
    expect(saved.ok()).toBe(true);
    entries.unshift(row);
    if (entries.length === 3) break;
  }
  // Shorten the first page only. The server handles the real cursor and deletion.
  await page.route(
    "**/api/me/bookmarks",
    async (route) => {
      const response = await route.fetch();
      const first = (await response.json()).items.slice(0, 2);
      await route.fulfill({
        response,
        json: { items: first, next_cursor: first[1].definition_id },
      });
    },
    { times: 1 },
  );
  await page.goto("/");
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  await button("Open menu").click();
  await button("Saved").click();
  const card = (n: number) =>
    page.getByRole("region", { name: entries[n].display_text, exact: true });
  await expect(card(1)).toBeVisible();
  await expect(card(2)).toHaveCount(0);
  await card(1).getByRole("button", { name: "Remove" }).click();
  await expect(card(1)).toHaveCount(0);
  await button("Show more").click();
  await expect(card(2)).toBeVisible();
  await expect(card(0)).toHaveCount(1);
});
