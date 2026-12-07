import { expect, test, type Page } from "@playwright/test";

import { agoraCli, totp } from "./helpers";

const PASSWORD = "e2e correct horse battery";
const PR = "https://github.com/arturbordignon/agora/pull/7";

async function register(page: Page, handle: string) {
  await page.goto("/join");
  await page.getByLabel("Handle").fill(handle);
  await page.getByLabel("Display name").fill(handle.replace("_", " "));
  await page.getByLabel("Email").fill(`${handle}@example.com`);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL("/");
}

test("a merged pull request becomes earnings", async ({ browser }) => {
  const founderPage = await (await browser.newContext()).newPage();
  const contributorPage = await (await browser.newContext()).newPage();

  // A contributor joins and posts.
  await register(contributorPage, "e2e_contributor");
  await contributorPage.getByPlaceholder("What are you working on?").fill("Looking for a bounty.");
  await contributorPage.getByRole("button", { name: "Publish" }).click();
  await expect(contributorPage.getByText("Looking for a bounty.")).toBeVisible();

  // The founder role is granted from the server CLI, never the web.
  await register(founderPage, "e2e_founder");
  agoraCli("founder", "assign", "e2e_founder");
  await founderPage.goto("/settings");
  await founderPage.getByRole("button", { name: "Set up two-factor" }).click();
  const secret = (await founderPage.locator("code").first().textContent())?.trim() ?? "";
  await founderPage.getByLabel("Code").fill(totp(secret));
  await founderPage.getByRole("button", { name: "Turn on two-factor" }).click();
  await expect(founderPage.getByText("On. You will be asked")).toBeVisible();

  // Create a bounty; the server asks for a step-up first.
  await founderPage.goto("/council/bounties/new");
  await founderPage.getByLabel("Title").fill("Write the Pix adapter");
  await founderPage.getByLabel("The work").fill("Implement the provider adapter.");
  await founderPage.getByLabel("Accepted when").fill("Adapter tests pass.");
  await founderPage.getByLabel("Amount").fill("500");
  await founderPage.getByRole("button", { name: "Create draft bounty" }).click();
  const dialog = founderPage.getByRole("dialog");
  await dialog.getByLabel("Password").fill(PASSWORD);
  await dialog.getByLabel("Authenticator code").fill(totp(secret, 1));
  await dialog.getByRole("button", { name: "Confirm" }).click();
  await expect(founderPage.getByRole("heading", { name: "Write the Pix adapter" })).toBeVisible();

  // Fund it through the sandbox provider's checkout.
  await founderPage.getByRole("button", { name: /^Fund/ }).click();
  await expect(founderPage).toHaveURL(/\/sandbox\/checkout\//);
  await founderPage.getByRole("button", { name: "Simulate successful payment" }).click();
  await expect(founderPage.getByText("Open", { exact: false }).first()).toBeVisible();
  await expect(founderPage.getByText("No real money has moved")).toBeVisible();
  const bountyUrl = founderPage.url();

  // The contributor claims it with a pull request.
  await contributorPage.goto(bountyUrl);
  await contributorPage.getByLabel("Pull request").fill(PR);
  await contributorPage.getByRole("button", { name: "Submit claim" }).click();
  await expect(contributorPage.getByText("Claim submitted.")).toBeVisible();

  // The founder awards the claim.
  await founderPage.reload();
  await founderPage.getByLabel("Review note").fill("Merged.");
  await founderPage.getByRole("button", { name: "Award bounty" }).click();
  await expect(founderPage.getByText("Accepted: Merged.")).toBeVisible();

  // The award shows in the contributor's earnings, but is not withdrawable yet.
  await contributorPage.goto("/earnings");
  await expect(contributorPage.getByText("Awarded", { exact: true })).toBeVisible();
  await expect(contributorPage.getByText(/R\$\s?500[.,]00/).first()).toBeVisible();
  await expect(contributorPage.getByRole("button", { name: "Request payout" })).toHaveCount(0);

  expect(agoraCli("ledger", "reconcile")).not.toContain("FAIL");
});

test("non-founders are refused by the server, not just the UI", async ({ request }) => {
  const response = await request.get("/v1/council/overview");
  expect(response.status()).toBe(401);
});
