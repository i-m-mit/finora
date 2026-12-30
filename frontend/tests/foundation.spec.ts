import { test, expect } from "@playwright/test";
test("private setup, year isolation, settings and lock", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (!r.url().startsWith("http://127.0.0.1:3101/"))
      errors.push("External request: " + r.url());
  });
  await page.goto("/");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const view = async (width: number, height: number) => {
    await page.setViewportSize({ width, height });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  };
  await expect(page.getByLabel("Full name")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await view(320, 700);
  await view(1440, 900);
  await page.screenshot({ path: "test-results/onboard.png" });
  await view(375, 812);
  await page.screenshot({ path: "test-results/mobile.png", fullPage: true });
  await view(820, 1024);
  await view(834, 1112);
  await view(390, 844);
  await button("Continue").click();
  await expect(page.locator("p[role=alert]")).toContainText("name");
  await page.getByLabel("Full name").fill("Synthetic Person");
  await page.getByLabel(/Date of birth/).fill("31022000");
  await button("Continue").click();
  await expect(page.locator("p[role=alert]")).toContainText("birth");
  await page.getByLabel(/Date of birth/).fill("21032000");
  await page.getByLabel("Default financial year").selectOption("FY_2025_26");
  await button("Continue").click();
  await button("Salary").click();
  await button("Continue").click();
  const password = "synthetic test phrase";
  await page.locator("input").nth(0).fill(password);
  await button("Create workspace").click();
  await expect(page.locator("p[role=alert]")).toContainText("match");
  await page.locator("input").nth(1).fill(password);
  await button("Create workspace").click();
  await expect(page.getByText("Financial overview")).toBeVisible();
  await view(320, 700);
  await expect(page.getByText("No records yet")).toHaveCount(3);
  await page.screenshot({ path: "test-results/small.png", fullPage: true });
  await page.getByLabel("Financial year").selectOption("TY_2026_27");
  await expect(page.getByText(/No income sources/)).toBeVisible();
  await page.getByLabel("Financial year").selectOption("FY_2025_26");
  await expect(page.getByText("Salary", { exact: false })).toBeVisible();
  await button("Privacy mode").click();
  await expect(page.getByText("••••")).toHaveCount(3);
  await button("Use dark mode").click();
  await expect(button("Use light mode")).toBeVisible();
  await button("Settings").click();
  await view(390, 844);
  await page.getByLabel("Full name").fill("Updated Person");
  await button("Save changes").click();
  await expect(page.getByRole("status")).toContainText("saved");
  await page.reload();
  await button("Settings").click();
  await expect(page.getByLabel("Full name")).toHaveValue("Updated Person");
  await view(1280, 800);
  await page.screenshot({ path: "test-results/settings.png", fullPage: true });
  const passwords = page.locator("input[type=password]");
  const replacement = password + " changed";
  await passwords.nth(0).fill(password);
  await passwords.nth(1).fill(replacement);
  await passwords.nth(2).fill(replacement);
  await button("Update password").click();
  await expect(page.getByRole("status")).toContainText("Password updated");
  await button("Dashboard").click();
  await button("Toggle sidebar").click();
  await page.screenshot({ path: "test-results/dashboard.png" });
  await button("Lock Finora").click();
  await page.locator("input").fill("wrong");
  await button("Unlock Finora").click();
  await expect(page.locator("p[role=alert]")).toContainText("Incorrect");
  await page.locator("input").fill(replacement);
  await button("Unlock Finora").click();
  await expect(page.getByText("Financial overview")).toBeVisible();
  await page.clock.install();
  await page.reload();
  await expect(page.getByText("Financial overview")).toBeVisible();
  await page.clock.fastForward("16:00");
  await expect(page.getByText("Welcome back")).toBeVisible();
  await expect
    .poll(
      async () => await (await page.request.get("/api/v1/profile")).status(),
    )
    .toBe(401);
  expect(errors).toEqual([]);
});

test("server unavailable and retry", async ({ page }) => {
  await page.route("**/api/v1/session", (route) => route.abort());
  await page.goto("/");
  await expect(page.getByText(/Cannot reach Finora/)).toBeVisible();
  await page.unroute("**/api/v1/session");
  await page.getByRole("button", { name: "Reconnect" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});
