import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const book = (p: Page) => p.getByRole("dialog");

async function createAccount(page: Page) {
  await button(page, "Create account").click();
  await page.getByLabel("Username").fill("Writer_" + randomUUID().slice(0, 8));
  await page.getByLabel("Passphrase").fill("A family of five pretend geese");
  await button(page, "Create account").click();
}

test("a member previews only public fields, sees matching phrases and submits a new meaning", async ({
  page,
}) => {
  test.setTimeout(60000);
  await page.goto("/");
  await button(page, "Open menu").click();
  await button(page, "Add a phrase").click();
  await createAccount(page);
  const story = "A private memory only our writer should see.";
  const meaning = "A farewell dance in the foyer " + randomUUID().slice(0, 6);
  await page.getByLabel("Word or phrase").fill("Doorway tax");
  await page.getByLabel("Meaning", { exact: true }).fill(meaning);
  await page.getByLabel("Example (optional)").fill("She twirled to pay the doorway tax.");
  await page.getByLabel("Private story (optional)").fill(story);
  await button(page, "Preview phrase").click();
  await expect(book(page)).toContainText("Public preview");
  await expect(book(page)).toContainText("Already in the dictionary");
  await expect(book(page)).toContainText("extra ten minutes");
  await expect(book(page)).toContainText("dog demands");
  await expect(book(page)).not.toContainText(story);
  await expect(book(page).locator("textarea")).toHaveCount(0);
  await button(page, "Edit").click();
  await expect(page.getByLabel("Private story (optional)")).toHaveValue(story);
  await button(page, "Preview phrase").click();
  await page.route(
    "**/api/definitions",
    (route) => route.fulfill({ status: 503, json: { message: "Please retry" } }),
    { times: 1 },
  );
  await button(page, "Submit for review").click();
  await expect(book(page)).toContainText("Please retry");
  await expect(book(page)).toContainText(meaning);
  await button(page, "Submit for review").click();
  await expect(book(page)).toContainText("Pending review");
  await expect(book(page)).toContainText(story);
  await button(page, "Sign out").click();
  await expect(book(page)).toContainText("You’re signed out.");
  await button(page, "Close").click();
  await page.locator("#q").fill("Doorway tax");
  await page.locator("#q").press("Enter");
  await expect(page.locator("#lead")).toHaveText("2 matches");
  await expect(page.locator("body")).not.toContainText(meaning);
  await expect(page.locator("body")).not.toContainText(story);
});

test("saved, usage and helpful actions can each be undone", async ({ page }) => {
  test.setTimeout(60000);
  await page.goto("/search?q=Chairdrobe");
  await button(page, "Save").click();
  await createAccount(page);
  await expect(book(page)).toHaveCount(0);
  await button(page, "Save").click();
  await expect(button(page, "Saved")).toHaveAttribute("aria-pressed", "true");
  await expect(button(page, "We say this too")).toHaveAttribute("aria-pressed", "false");
  await button(page, "Open menu").click();
  await book(page).getByRole("button", { name: "Saved", exact: true }).click();
  await expect(book(page)).toContainText("Chairdrobe");
  await button(page, "Remove").click();
  await expect(book(page)).toContainText("No saved phrases yet.");
  await button(page, "Close").click();
  await expect(button(page, "Save")).toHaveAttribute("aria-pressed", "false");
  for (const label of ["We say this too", "Helpful"]) {
    await button(page, label).click();
    await expect(button(page, label)).toHaveAttribute("aria-pressed", "true");
  }
  await button(page, "Open menu").click();
  await button(page, "My words").click();
  await expect(book(page)).toContainText("Chairdrobe");
  await button(page, "Close").click();
  await page.reload();
  for (const label of ["We say this too", "Helpful"]) {
    await expect(button(page, label)).toHaveAttribute("aria-pressed", "true");
    await button(page, label).click();
    await expect(button(page, label)).toHaveAttribute("aria-pressed", "false");
  }
  await button(page, "Open menu").click();
  await button(page, "My words").click();
  await expect(book(page)).toContainText("You have no stories yet");
  await button(page, "Sign out").click();
  await expect(book(page)).toContainText("You’re signed out.");
});
