import { test, expect } from "@playwright/test";

test("review rule, classify recurring entries, match, inspect, unlink and split payments", async ({
  page,
}) => {
  test.setTimeout(70000);
  page.setDefaultTimeout(6000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (
      !r.url().startsWith("http://finora.localhost:3105/") &&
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
  await page.goto("http://finora.localhost:3105/");
  await input("Full name").fill("Synthetic Reviewer");
  await page.getByLabel("Default financial year").selectOption("FY_2025_26");
  await btn("Continue").click();
  await btn("Skip for now").click();
  for (const i of [0, 1])
    await page
      .locator("input[type=password]")
      .nth(i)
      .fill("Synthetic local review");
  await btn("Create workspace").click();
  await btn("Review").click();
  await expect(page.getByText("Nothing needs review.")).toBeVisible();
  await btn("Rules").click();
  await btn("New rule").click();
  await input("Match text").fill("BIGBASKET");
  await input("Category").fill("Groceries");
  await btn("Save rule").click();
  await btn("Edit rule BIGBASKET").click();
  await page
    .getByRole("combobox", { name: "Match by" })
    .selectOption("Merchant");
  await btn("Save rule").click();
  await expect(
    page.getByText("Debit · Merchant · Suggest only", { exact: true }),
  ).toBeVisible();
  await btn("Bank accounts").click();
  await btn("Add bank account").click();
  await input("Account name").fill("Spending");
  await input("Bank name").fill("Example Bank");
  await input("Last four digits").fill("1234");
  await input("Opening balance (₹)").fill("1000");
  await btn("Save account").click();
  await expect(page.getByText("₹1,000.00")).toBeVisible();
  await btn("Import centre").click();
  await page.locator("input[type=file]").setInputFiles({
    name: "synthetic.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Date,Description,Amount\n01/04/2025,BIGBASKET,-120\n02/04/2025,BIGBASKET refund,20\n03/04/2025,Loan payment,-50\n04/04/2025,UPI SWIGGY,-40\n",
    ),
  });
  await btn("Read columns").click();
  await btn("Preview import").click();
  await expect(page.getByText(/Will apply · Dining/)).toBeVisible();
  await btn("Confirm import").click();
  await btn("Review transactions").click();
  await expect(page.getByText("Needs review · 3")).toBeVisible();
  await view(1280);
  await page.screenshot({
    path: "test-results/review-desktop.png",
    fullPage: true,
  });
  await view(320);
  await page.screenshot({
    path: "test-results/review-phone.png",
    fullPage: true,
  });
  await btn("Review suggestion").click();
  await expect(input("Category")).toHaveValue("Groceries");
  await page.getByLabel(/Automatically apply/).check();
  await btn("Approve classification").click();
  await expect(page.getByText("Needs review · 2")).toBeVisible();
  const row = (text: string) =>
    page.locator("section.review-row").filter({ hasText: text });
  await row("BIGBASKET refund")
    .getByRole("button", { name: "Find match" })
    .click();
  await page.getByLabel(/Relationship to/).selectOption("Refund");
  await view(375);
  await page.screenshot({ path: "test-results/reconcile.png" });
  await page
    .getByRole("button", { name: /View source/ })
    .last()
    .click();
  await expect(page.getByText(/Posting history/)).toBeVisible();
  await btn("Close").last().click();
  await btn("Confirm match").click();
  await expect(page.getByText("Needs review · 1")).toBeVisible();
  await btn("Edit & split").click();
  await page
    .getByRole("combobox", { name: "Treatment" })
    .selectOption("Loan repayment");
  await input("Interest (₹)").fill("51");
  await btn("Save correction").click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText(
    "nonnegative charges",
  );
  await input("Interest (₹)").fill("5.25");
  await input("Principal category").fill("Vehicle loan");
  await btn("Save correction").click();
  await expect(page.getByText("Nothing needs review.")).toBeVisible();
  await btn("Dashboard").click();
  await expect(
    page.getByText("₹145.25", { exact: true }).first(),
  ).toBeVisible();
  await btn("Review").click();
  await btn("Matched").click();
  await btn("View match").first().click();
  await page.getByText("Unlink match", { exact: true }).click();
  await input("Reason for unlinking").fill("Wrong purchase");
  await btn("Confirm unlink").click();
  await expect(page.getByText("No transactions here yet.")).toBeVisible();
  await btn("All activity").click();
  await btn("BIGBASKET").click();
  await expect(page.getByText(/Unlinked .*Wrong purchase/)).toBeVisible();
  await btn("Close").click();
  await row("UPI SWIGGY")
    .getByRole("button", { name: "Flag for review" })
    .click();
  await expect(page.getByText("Review status updated.")).toBeVisible();
  await btn("Queue").click();
  await expect(page.getByText("Needs review · 2")).toBeVisible();
  await input("Select UPI SWIGGY").check();
  await input("Select BIGBASKET refund").check();
  await btn("Classify selected (2)").click();
  await expect(page.getByText(/Select only credits/)).toBeVisible();
  await btn("Close").click();
  await btn("Privacy mode").click();
  await expect(page.getByText(/Turn off privacy mode to review/)).toBeVisible();
  await expect(page.getByText("BIGBASKET refund")).toHaveCount(0);
  await btn("Lock Finora").click();
  await expect(btn("Unlock Finora")).toBeVisible();
  expect(errors).toEqual([]);
});
