import { test, expect } from "@playwright/test";

import { loginAs, registerTestUser, type TestUser } from "./helpers";

let user: TestUser;

test.beforeAll(async () => {
  user = await registerTestUser("nav");
});

test.beforeEach(async ({ page }) => {
  await loginAs(page, user);
});

test.describe("PerOSna workspace navigation", () => {
  test("Home workspace loads", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { name: "What are you spending time on?" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "PerOSna workspace" })).toBeVisible();
  });

  test("Explore and Inbox views are reachable from workspace navigation", async ({ page }) => {
    const workspace = page.getByRole("navigation", { name: "PerOSna workspace" });
    await workspace.getByRole("button", { name: "Explore" }).click();
    await expect(workspace.getByRole("button", { name: "Explore" })).toHaveAttribute("aria-current", "page");
    await workspace.getByRole("button", { name: "Inbox" }).click();
    await expect(workspace.getByRole("button", { name: "Inbox" })).toHaveAttribute("aria-current", "page");
  });

  test("global search opens from the workspace header", async ({ page }) => {
    await page.getByRole("textbox", { name: "Search all PerOSna" }).fill("research");
    await expect(page.getByRole("heading", { name: "Find anything" })).toBeVisible();
  });

  test("global Timeline route loads", async ({ page }) => {
    await page.goto("/timeline");
    await expect(page).toHaveURL(/\/timeline$/);
    await expect(page.getByRole("heading", { name: "Timeline" })).toBeVisible();
  });

  test("Tracking workspace route loads", async ({ page }) => {
    await page.goto("/tracking");
    await expect(page).toHaveURL(/\/tracking$/);
    await expect(page.getByRole("heading", { name: "Planning & tracking" })).toBeVisible();
  });
});

test.describe("Account menu navigation", () => {
  test("Settings page loads from the account menu and shows the current user's details", async ({ page }) => {
    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("menuitem", { name: "Settings" }).click();

    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
    await expect(page.getByText(user.email)).toBeVisible();
  });
});

test.describe("Permission-gated routes", () => {
  test("a standard user is redirected to /forbidden when visiting /users directly", async ({ page }) => {
    await page.goto("/users");

    await page.waitForURL("**/forbidden");
    await expect(page.getByRole("heading", { name: "403 - Access Denied" })).toBeVisible();
    await page.goto("/dashboard");
    await page.getByRole("button", { name: "Account menu" }).click();
    await expect(page.getByRole("menuitem", { name: "Users" })).toHaveCount(0);
  });
});

test.describe("Catch-all", () => {
  test("an unknown path renders the 404 page", async ({ page }) => {
    await page.goto("/this-route-does-not-exist");

    await expect(page.getByRole("heading", { name: "404 - Page Not Found" })).toBeVisible();
  });
});
