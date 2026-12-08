import { test, expect } from "@playwright/test";
import { loginAs, registerTestUser, type TestUser } from "./helpers";

let user: TestUser;
test.beforeAll(async () => { user = await registerTestUser("nav"); });
test.beforeEach(async ({ page }) => { await loginAs(page, user); });

test.describe("PerOSna workspace", () => {
  test("Home loads with the authenticated identity", async ({ page }) => {
    await expect(page.getByRole("heading", { name: "What are you spending time on?" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Account menu" })).toContainText(user.name);
  });

  test("Explore and Inbox are reachable", async ({ page }) => {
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
    await expect(page).toHaveURL((url) => url.pathname === "/timeline");
    await expect(page.getByRole("heading", { name: "Timeline" })).toBeVisible();
  });

  test("Tracking workspace route loads", async ({ page }) => {
    await page.goto("/tracking");
    await expect(page).toHaveURL((url) => url.pathname === "/tracking");
    await expect(page.getByRole("heading", { name: "Planning & tracking" })).toBeVisible();
  });
});

test("Account menu opens Settings and shows the authenticated user's details", async ({ page }) => {
  await page.getByRole("button", { name: "Account menu" }).click();
  await expect(page.getByRole("menu")).toContainText(user.email);
  await page.getByRole("menuitem", { name: "Settings" }).click();
  await expect(page).toHaveURL((url) => url.pathname === "/settings");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await expect(page.getByText(user.email)).toBeVisible();
});

test("a standard user is denied the administrative Users route", async ({ page }) => {
  await page.goto("/users");
  await expect(page).toHaveURL((url) => url.pathname === "/forbidden");
  await expect(page.getByRole("heading", { name: "403 - Access Denied" })).toBeVisible();
});

test("unknown paths render the 404 page", async ({ page }) => {
  await page.goto("/this-route-does-not-exist");
  await expect(page.getByRole("heading", { name: "404 - Page Not Found" })).toBeVisible();
});
