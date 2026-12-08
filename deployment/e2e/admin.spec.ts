import { test, expect } from "@playwright/test";
import { loginAs, registerTestUser, seededAdmin, type TestUser } from "./helpers";

let member: TestUser;
test.beforeAll(async () => { member = await registerTestUser("role-target"); });

test.describe("Role assignment", () => {
  test("the seeded admin can reach Users but cannot edit their own roles", async ({ page }) => {
    await loginAs(page, seededAdmin);
    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("menuitem", { name: "Users" }).click();
    await expect(page).toHaveURL((url) => url.pathname === "/users");
    await expect(page.getByRole("heading", { name: "Users" })).toBeVisible();
    const adminRow = page.getByRole("row", { name: new RegExp(seededAdmin.email) });
    await expect(adminRow.getByText("You")).toBeVisible();
    await expect(adminRow.getByRole("button", { name: /Edit roles/ })).toHaveCount(0);
  });

  test("granting a role takes effect for an already signed-in user", async ({ browser }) => {
    const memberContext = await browser.newContext();
    const memberPage = await memberContext.newPage();
    await loginAs(memberPage, member);
    await memberPage.goto("/users");
    await expect(memberPage).toHaveURL((url) => url.pathname === "/forbidden");

    const adminContext = await browser.newContext();
    const adminPage = await adminContext.newPage();
    await loginAs(adminPage, seededAdmin);
    await adminPage.goto("/users");
    const memberRow = adminPage.getByRole("row", { name: new RegExp(member.email) });
    await memberRow.getByRole("button", { name: /Edit roles/ }).click();
    const dialog = adminPage.getByRole("dialog");
    await dialog.getByRole("checkbox", { name: /^manager/i }).check();
    await dialog.getByRole("button", { name: "Save roles" }).click();
    await expect(dialog).not.toBeVisible();
    await expect(adminPage.getByRole("row", { name: new RegExp(member.email) })).toContainText("manager");

    await memberPage.goto("/users");
    await expect(memberPage).toHaveURL((url) => url.pathname === "/forbidden");
    await expect(memberPage.getByRole("heading", { name: "Users" })).toBeVisible();
    await memberContext.close();
    await adminContext.close();
  });
});
