import { expect, test, type Page } from "@playwright/test";

import { agoraCli, totp } from "./helpers";

const PASSWORD = "e2e correct horse battery";

async function register(page: Page, handle: string) {
  await page.goto("/join");
  await page.getByLabel("Handle").fill(handle);
  await page.getByLabel("Email").fill(`${handle}@example.com`);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL("/");
}

test("a designer sells a theme and a buyer uses it", async ({ browser }) => {
  const designer = await (await browser.newContext()).newPage();
  const founder = await (await browser.newContext()).newPage();
  const buyer = await (await browser.newContext()).newPage();

  // The designer makes a paid theme starting from Feira.
  await register(designer, "e2e_designer");
  await designer.goto("/themes/new");
  await designer.getByLabel("Name").fill("Mangue");
  await designer.getByLabel("Address").fill("mangue");
  await designer.getByLabel("Price in BRL").fill("12");
  await designer.getByLabel("Start from").selectOption("feira");
  await expect(designer.getByText("Readable in light and dark", { exact: true })).toBeVisible();
  await designer.getByRole("button", { name: "Save draft" }).click();
  await expect(designer.getByRole("heading", { name: "Mangue" })).toBeVisible();
  await designer.getByRole("button", { name: "Submit for review" }).click();
  await expect(designer.getByText("Waiting for the founder's review")).toBeVisible();

  // The founder lists it.
  await register(founder, "e2e_theme_founder");
  agoraCli("founder", "transfer", "e2e_theme_founder");
  await founder.goto("/settings");
  await founder.getByRole("button", { name: "Set up two-factor" }).click();
  const secret = (await founder.locator("code").first().textContent())?.trim() ?? "";
  await founder.getByLabel("Code").fill(totp(secret));
  await founder.getByRole("button", { name: "Turn on two-factor" }).click();
  await founder.goto("/themes/mangue");
  await founder.getByRole("button", { name: "List in the store" }).click();
  const dialog = founder.getByRole("dialog");
  await dialog.getByLabel("Password").fill(PASSWORD);
  await dialog.getByLabel("Authenticator code").fill(totp(secret, 1));
  await dialog.getByRole("button", { name: "Confirm" }).click();
  await expect(founder.getByText("Reviewed")).toBeVisible();

  // A buyer tries it, buys it through the sandbox checkout, and uses it.
  await register(buyer, "e2e_buyer");
  await buyer.goto("/themes/mangue");
  await buyer.getByRole("button", { name: "Try it on AGORA" }).click();
  await expect(buyer.getByText("Previewing")).toBeVisible();
  await buyer.getByRole("button", { name: "Cancel" }).click();
  await buyer.getByRole("button", { name: "Buy" }).click();
  await expect(buyer).toHaveURL(/\/sandbox\/checkout\//);
  await buyer.getByRole("button", { name: "Simulate successful payment" }).click();
  await expect(buyer).toHaveURL("/themes/mangue");
  await buyer.getByRole("button", { name: "Use theme" }).click();
  await expect(buyer.getByText("In use")).toBeVisible();
  const rail = await buyer.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue("--t-rail").trim(),
  );
  expect(rail).toBe("#ffd60a");

  // The designer sees the sale in earnings.
  await designer.goto("/earnings");
  await expect(designer.getByText("Mangue")).toBeVisible();
  expect(agoraCli("ledger", "reconcile")).not.toContain("FAIL");
});
