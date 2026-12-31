import { expect, test, type Page } from "@playwright/test";

async function submit(page: Page, query: string) {
  const input = page.getByRole("textbox", { name: "Search words, phrases or meanings" });
  await input.fill(query);
  await input.press("Enter");
}

async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
}

test("search, compare both meanings, switch views and reopen a specific meaning", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.locator(".meteor").first()).toBeVisible();
  await expect(page.locator("#views")).toHaveCount(0);
  await fits(page);
  await submit(page, "Doorway tax");
  await expect(page.getByRole("heading", { name: "2 matches" })).toBeVisible();
  await expect(page.locator(".node").filter({ hasText: "Doorway tax" })).toHaveCount(2);
  await expect(page.locator("#detail")).toContainText("extra ten minutes");
  await expect(page.locator("#detail")).toContainText("38 people say this");
  await fits(page);
  await page.getByRole("button", { name: "Another meaning" }).click();
  await expect(page.locator("#detail")).toContainText("puppy");
  await page.getByRole("button", { name: "List", exact: true }).click();
  const results = page.locator(".item").filter({ hasText: "Doorway tax" });
  await expect(results).toHaveCount(2);
  await expect(results.nth(1)).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("main")).not.toContainText("extra chore");
  await fits(page);
  await results.first().click();
  await expect(page.locator("#detail")).toContainText("Maya");
  await page.getByRole("button", { name: "Galaxy", exact: true }).click();
  await page.locator(".node").filter({ hasText: "Doorway tax" }).nth(1).click();
  await expect(page.locator("#detail")).toContainText("Milo");
  await page.getByRole("link", { name: "Direct link" }).click();
  await expect(page).toHaveURL(/\/meaning\/[0-9a-f-]+$/);
  await page.reload();
  await expect(page.locator("#detail")).toContainText("puppy");
  const shared = page.url();
  await page.getByRole("button", { name: "Another meaning" }).click();
  await expect(page.locator("#detail")).toContainText("Maya");
  expect(page.url()).not.toBe(shared);
  await page.locator("#wordmark").click();
  await expect(page.locator("#q")).toHaveValue("");
  await expect(page.locator("#detail")).toHaveCount(0);
});

test("meteors move, pause and open the phrase on their label", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/");
  const meteor = page.locator(".meteor").first();
  await expect(meteor).toBeVisible();
  const x = async () => (await meteor.boundingBox())!.x;
  const start = await x();
  await expect.poll(async () => Math.abs((await x()) - start)).toBeGreaterThan(3);
  await page.locator("#pause").click();
  await expect(page.locator("#pause")).toHaveText("Play");
  const still = await x();
  await page.waitForTimeout(200);
  expect(Math.abs((await x()) - still)).toBeLessThan(1);
  const label = await meteor.locator(".slip").innerText();
  await meteor.click();
  await expect(page.locator("#detail h2")).toHaveText(label);
  await fits(page);
});

test("reduced motion, keyboard navigation and approved-only browsing", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.locator("#pause")).toHaveText("Play");
  await page.keyboard.press("/");
  await expect(page.locator("#q")).toBeFocused();
  await submit(page, "Pancake moon");
  await expect(page.getByText("No matches yet")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator("#menu").click();
  await page.getByRole("button", { name: "All phrases" }).click();
  await expect(page.locator(".listbox .item")).toHaveCount(16);
  await expect(page.locator(".listbox")).not.toContainText("Pancake moon");
  await fits(page);
  await page.locator("#back").click();
  await page.locator(".meteor").first().press("Enter");
  await expect(page.locator("#detail h2")).toBeVisible();
});

test("a failed lookup can be retried without losing the query", async ({ page }) => {
  await page.goto("/");
  await page.route(
    "**/api/terms?*",
    (route) => route.fulfill({ status: 503, json: { message: "Unavailable" } }),
    { times: 1 },
  );
  await submit(page, "stuck saying goodbye");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.locator("#detail h2")).toHaveText("Doorway tax");
  await expect(page.locator("#q")).toHaveValue("stuck saying goodbye");
});

test("an unpublished meaning has no visible content and a route back home", async ({ page }) => {
  const response = await page.goto("/meaning/1fa4772c-a470-553e-b32d-3a41e649cb94");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "This entry is unavailable." })).toBeVisible();
  await expect(page.locator("#detail")).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText("extra chore");
  await page.getByRole("button", { name: "New search" }).click();
  await expect(page.locator(".meteor").first()).toBeVisible();
});
