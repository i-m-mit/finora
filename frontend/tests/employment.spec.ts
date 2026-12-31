import { test, expect } from "@playwright/test";

test("employment: verify documents, compare pay, inspect both sources and undo", async ({
  page,
}) => {
  test.setTimeout(70000);
  page.setDefaultTimeout(6000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (
      !r.url().startsWith("http://finora.localhost:3106/") &&
      !r.url().startsWith("data:")
    )
      errors.push("Non-local request");
  });
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  const input = (name: string) => page.getByLabel(name, { exact: true });
  const view = async (width: number) => {
    await page.setViewportSize({ width, height: 860 });
    await expect
      .poll(() =>
        page.evaluate(
          () =>
            document.documentElement.scrollWidth <= innerWidth &&
            Array.from(document.querySelectorAll("dialog[open]")).every(
              (el) => el.scrollWidth <= el.clientWidth + 1,
            ),
        ),
      )
      .toBe(true);
  };
  await page.goto("http://finora.localhost:3106/");
  await input("Full name").fill("Synthetic Earner");
  await page.getByLabel("Default financial year").selectOption("FY_2025_26");
  await btn("Continue").click();
  await btn("Skip for now").click();
  for (const i of [0, 1])
    await page
      .locator("input[type=password]")
      .nth(i)
      .fill("Synthetic local review");
  await btn("Create workspace").click();

  const choose = (name: string, value: string) =>
    page.getByRole("combobox", { name, exact: true }).selectOption(value);
  const check = () => page.getByLabel(/I checked the source/).check();
  await btn("Employment").click();
  await expect(page.getByText("Add your first employer")).toBeVisible();
  await view(320);
  await btn("Add employer").click();
  await input("Employer name").fill("Example Works");
  await input("Employer TAN").fill("TEST12345A");
  await input("Start date").fill("2025-04-01");
  await input("End date").fill("2025-03-31");
  await btn("Save employer").click();
  await expect(page.getByText(/Employment cannot end/)).toBeVisible();
  await input("End date").fill("2025-05-31");
  await btn("Save employer").click();
  await expect(page.getByText(/Missing payslips/)).toBeVisible();
  await btn("Add record").click();
  await choose("Evidence", "-1");
  await page.locator("input[type=file]").setInputFiles({
    name: "example.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Pay date,2025-04-30\nBasic salary,80000,80000\nHRA,20000,20000\nGross salary,100000,100000\nNet salary,85000,85000\nEmployee PF,5000,5000\nTDS,10000,10000\n",
    ),
  });
  await input("Vault month").fill("2025-04");
  await btn("Read document").click();
  await expect(input("YTD Gross salary")).toHaveValue("100000");
  await expect(input("Recognition date")).toHaveValue("2025-04-30");
  await view(320);
  await page.screenshot({ path: "test-results/pay-input.png" });
  await input("Total deductions").fill("10");
  await check();
  await btn("Confirm record").click();
  await expect(page.getByText(/Gross less total deductions/)).toBeVisible();
  await input("Total deductions").fill("15000");
  await btn("Confirm record").click();
  await btn("Compare credits").click();
  await expect(page.getByText(/No eligible credits/)).toBeVisible();
  await btn("Close").click();
  await btn("Overview").click();
  await expect(page.getByText("Missing payslips · May 2025")).toBeVisible();
  await choose("Compare component", "TDS");
  await expect(page.locator(".pay-month").first()).toContainText("₹10,000.00");
  await view(1280);
  await page.screenshot({ path: "test-results/salary.png", fullPage: true });
  await btn("Bank accounts").click();
  await btn("Add bank account").click();
  await input("Account name").fill("Everyday");
  await input("Bank name").fill("Example Bank");
  await input("Last four digits").fill("1234");
  await input("Opening balance (₹)").fill("0");
  await btn("Save account").click();
  await expect(btn("Manage")).toBeVisible();
  await btn("Transactions").click();
  await btn("Add transaction").click();
  await input("Transaction date").fill("2025-05-01");
  await input("Amount (₹)").fill("85000");
  await input("Description").fill("Example Works salary");
  await page
    .getByRole("dialog")
    .getByRole("combobox", { name: "Treatment" })
    .selectOption("Income");
  await page
    .getByRole("dialog")
    .getByLabel("Category", { exact: true })
    .fill("Salary");
  await btn("Save transaction").click();
  await expect(page.getByText("Example Works salary")).toBeVisible();
  await btn("Employment").click();
  await btn("Records").click();
  await btn("Compare credits").click();
  await btn("Confirm exact match").click();
  await expect(page.getByText(/Net pay matches/)).toBeVisible();
  await page.getByRole("button", { name: /Bank #/ }).click();
  await page.getByRole("button", { name: /Example Works · payslip/ }).click();
  await expect(page.getByText(/Download original · example.csv/)).toBeVisible();
  await page.keyboard.press("Escape");
  await btn("Close").click();
  await btn("Add record").click();
  await choose("Record type", "Form 16");
  await input("Recognition date").fill("2026-03-31");
  await input("Gross salary").fill("100000");
  await input("TDS").fill("9000");
  await input("Source note").fill("Generated example");
  await check();
  await btn("Confirm record").click();
  await expect(
    page.getByText("Generated example", { exact: false }),
  ).toBeVisible();
  await btn("Compare sources").click();
  await expect(page.getByText(/lower than Employer slips/)).toBeVisible();
  const diff = page
    .locator(".review-row")
    .filter({ hasText: "lower than Employer slips" });
  await expect(diff).toContainText("₹9,000.00");
  await expect(diff).toContainText("₹10,000.00");
  for (const id of [1, 2]) {
    await diff.getByRole("button", { name: "Source #" + id }).click();
    await expect(
      page.getByRole("dialog").getByText("TDS", { exact: true }),
    ).toBeVisible();
    await btn("Close").click();
  }
  await view(375);
  await diff.scrollIntoViewIfNeeded();
  await page.screenshot({ path: "test-results/salary-review.png" });
  await view(320);
  await page.emulateMedia({ media: "print" });
  await expect(btn("Print report")).not.toBeVisible();
  await expect(diff).toBeVisible();
  await expect(page.locator(".pay-bank")).toContainText("₹85,000.00");
  expect((await page.pdf({ format: "A4" })).length).toBeGreaterThan(1000);
  await page.emulateMedia({ media: "screen" });
  await btn("Dashboard").click();
  await expect(
    page.getByRole("button", { name: /income.*1,00,000/i }).first(),
  ).toBeVisible();
  await btn("Employment").click();
  await btn("Records").click();
  await btn("Unlink credit").click();
  await input("Reason").fill("Check bank");
  await btn("Confirm unlink").click();
  await expect(btn("Compare credits")).toBeVisible();
  await btn("Correct").last().click();
  await input("TDS").fill("10000");
  await check();
  await btn("Save correction").click();
  await expect(page.getByText("Source #3")).toBeVisible();
  await btn("Withdraw").last().click();
  await input("Reason").fill("Duplicate");
  await btn("Confirm withdrawal").click();
  await expect(page.getByText(/Generated example/)).not.toBeVisible();
  await page.getByText("Withdrawals & revisions").click();
  await expect(page.getByText(/Replaced by correction/)).toBeVisible();
  await btn("Add employer").click();
  await input("Employer name").fill("Second Works");
  await input("Start date").fill("2025-06-01");
  await btn("Save employer").click();
  await choose("Show employment", "2");
  await btn("Add record").click();
  await choose("Record type", "Form 16");
  await input("Recognition date").fill("2026-03-31");
  await page.getByRole("checkbox", { name: "Example Works" }).check();
  await input("Gross salary").fill("300000");
  await input("Prior salary included").fill("100000");
  await input("Source note").fill("Consolidated");
  await check();
  await btn("Confirm record").click();
  await expect(page.getByText(/Includes: Example Works/)).toBeVisible();
  await btn("Reconciliation").click();
  await expect(
    page.locator(".review-row").filter({ hasText: "Prior salary included" }),
  ).toContainText("Amounts agree");
  await btn("Use dark mode").click();
  await expect(btn("Use light mode")).toBeVisible();
  await view(320);
  await choose("Financial year", "TY_2026_27");
  await expect(page.getByText("No payslips yet")).toBeVisible();
  await btn("Add record").click();
  await choose("Record type", "Form 130");
  await expect(
    page.getByRole("option", { name: "Form 16", exact: true }),
  ).toHaveCount(0);
  await btn("Close").click();
  await btn("Privacy mode").click();
  await expect(page.getByText(/Turn off privacy mode/)).toBeVisible();
  await expect(page.getByText(/Example Works/)).toHaveCount(0);
  await btn("Lock Finora").click();
  await expect(btn("Unlock Finora")).toBeVisible();
  expect(
    (
      await page.request.get(
        "http://finora.localhost:3106/api/v1/employment/FY_2025_26",
      )
    ).status(),
  ).toBe(401);
  expect(errors).toEqual([]);
});
