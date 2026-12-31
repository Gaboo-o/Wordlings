import { test, expect, type Page } from "@playwright/test";

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
test("a local description finds a meaning without resending on view changes or refresh", async ({
  page,
}) => {
  test.setTimeout(60000);
  const requests: string[] = [];
  page.on("request", (r) => {
    if (r.url().endsWith("/api/search/meaning")) requests.push(r.postData() ?? "");
  });
  await page.goto("/");
  await button(page, "Meaning").click();
  await expect(page.locator("#privacy-hint")).toContainText("Local AI");
  const q = "We say goodbye and nobody leaves";
  await page.locator("#q").fill(q);
  expect(requests).toHaveLength(0);
  await page.locator("#q").press("Enter");
  await expect(page.locator("#detail")).toContainText("extra ten minutes", { timeout: 25000 });
  expect(requests.map((x) => JSON.parse(x))).toEqual([{ provider: "local", q }]);
  expect(new URL(page.url()).search).toBe("?mode=meaning");
  await expect(page.locator(".node").first()).toHaveAttribute("aria-pressed", "true");
  await button(page, "List").click();
  await expect(page.locator(".item").first()).toContainText("Doorway tax");
  await button(page, "Galaxy").click();
  await page.locator(".node").nth(1).click();
  await expect(page.locator("#detail")).not.toContainText("extra ten minutes");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.reload();
  await expect(page.locator("body")).toContainText("Describe it again");
  await expect(page.locator("#q")).toHaveValue("");
  expect(requests).toHaveLength(1);
});
test("no match and transparent fallback with no implicit cloud request", async ({ page }) => {
  test.setTimeout(60000);
  await page.goto("/");
  await button(page, "Meaning").click();
  await page.locator("#q").fill("skydiving from an airplane");
  await button(page, "Search").click();
  await expect(page.getByRole("heading", { name: "No matches yet" })).toBeVisible({
    timeout: 25000,
  });
  await page.route("**/api/search/options", (r) => r.fulfill({ json: { provider: "cloudflare" } }));
  await page.goto("/");
  await button(page, "Meaning").click();
  await expect(page.locator("#privacy-hint")).toContainText("Cloudflare");
  await page.locator("#q").fill("Doorway tax");
  // A deployment/provider mismatch must return lexical results without
  // submitting to the newly configured encoder.
  await button(page, "Search").click();
  await expect(page.locator(".fallback")).toContainText("word matching");
  await expect(page.locator("#lead")).toHaveText("2 matches");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
