import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const pass = "My pretend kitchen has six moons";
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const dialog = (page: Page) => page.getByRole("dialog");
const editor = (page: Page) => page.getByRole("textbox", { name: "My private story" });
async function fill(page: Page, username: string) {
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Passphrase").fill(pass);
}
async function signup(page: Page, username: string) {
  await button(page, "Create account").click();
  await fill(page, username);
  await button(page, "Create account").click();
  await expect(editor(page)).toBeVisible();
}
async function signOut(page: Page) {
  await button(page, "My words").click();
  await button(page, "Sign out").click();
  await expect(dialog(page)).toContainText("You’re signed out.");
  await button(page, "Close").click();
}

test("a guest keeps the chosen meaning through signup, revision, logout and deletion", async ({
  page,
}) => {
  test.setTimeout(70000);
  const username = "Family_" + randomUUID().slice(0, 10).replace("-", "");
  const story = "Grandpa told one last story about an imaginary canoe.";
  await page.goto("/search?q=Doorway+tax");
  await button(page, "Another meaning").click();
  await expect(page.locator("#detail")).toContainText("puppy");
  await button(page, "My private story").click();
  await expect(dialog(page)).toContainText("Sign in");
  await signup(page, username);
  await expect(dialog(page)).toContainText("dog demands");
  await editor(page).fill(story);
  await button(page, "Save story").click();
  await expect(dialog(page)).toContainText("Story saved.");
  await button(page, "Open meaning").click();
  await page.reload();
  await button(page, "My private story").click();
  await expect(editor(page)).toHaveValue(story);
  await editor(page).fill(story + " Again!");
  await button(page, "Save story").click();
  await expect(dialog(page)).toContainText("Story saved.");
  await button(page, "My words").click();
  await expect(dialog(page)).toContainText("Again!");
  await dialog(page).getByText("Doorway tax", { exact: true }).click();
  await expect(editor(page)).toHaveValue(story + " Again!");
  const other = await page.context().newPage();
  await other.goto("/search?q=Doorway+tax");
  await button(other, "Open menu").click();
  await button(other, "My words").click();
  await expect(dialog(other)).toContainText("Again!");
  await signOut(page);
  await expect(dialog(other)).toHaveCount(0);
  await other.close();
  await expect(page.locator("body")).not.toContainText(story);
  await button(page, "My private story").click();
  await fill(page, username.toLowerCase());
  await button(page, "Sign in").click();
  await expect(editor(page)).toHaveValue(story + " Again!");
  await button(page, "Delete story").click();
  await button(page, "Keep editing").click();
  await expect(editor(page)).toBeVisible();
  await button(page, "Delete story").click();
  await button(page, "Confirm delete").click();
  await expect(dialog(page)).toContainText("You have no stories yet");
  await button(page, "Sign out").click();
  await expect(dialog(page)).toContainText("You’re signed out.");
});

test("network errors preserve a draft and closing it requires confirmation", async ({ page }) => {
  await page.goto("/search?q=Chairdrobe");
  await button(page, "My private story").click();
  await signup(page, "Fable_" + randomUUID().slice(0, 8));
  const content = "A chair named Nora";
  await editor(page).fill(content);
  await page.route(
    "**/api/me/stories/*",
    (route) => route.fulfill({ status: 503, json: { message: "Try again." } }),
    { times: 1 },
  );
  await button(page, "Save story").click();
  await expect(dialog(page).getByRole("alert")).toBeVisible();
  await expect(editor(page)).toHaveValue(content);
  await page.keyboard.press("Escape");
  await button(page, "Keep editing").click();
  await button(page, "Save story").click();
  await expect(dialog(page)).toContainText("Story saved.");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  await signOut(page);
});
