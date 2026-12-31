import { test, expect } from "@playwright/test";
test("manage accounts, split, correct, import, drill down and restore", async ({
  page,
}, testInfo) => {
  test.setTimeout(60000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (!/^http:\/\/127\.0\.0\.1:310[23]\//.test(r.url()))
      errors.push("External request");
  });
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  const input = (label: string) => page.getByLabel(label, { exact: true });
  const view = async (width: number, height: number) => {
    await page.setViewportSize({ width, height });
    await expect
      .poll(() =>
        page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      )
      .toBe(true);
  };
  const password = "Synthetic finance password";
  const phrase = "Protected synthetic backup";
  await page.goto("http://127.0.0.1:3102/");
  await input("Full name").fill("Example Person");
  await page.getByLabel("Default financial year").selectOption("FY_2025_26");
  await btn("Continue").click();
  await btn("Skip for now").click();
  await page.locator("input[type=password]").nth(0).fill(password);
  await page.locator("input[type=password]").nth(1).fill(password);
  await btn("Create workspace").click();
  await btn("Add bank account").click();
  await input("Account name").fill("Everyday");
  await input("Bank name").fill("Example Bank");
  await input("Last four digits").fill("1234");
  await input("Opening balance (₹)").fill("1000");
  await btn("Save account").click();
  await expect(page.getByText("₹1,000.00")).toBeVisible();
  await btn("Credit cards").click();
  await btn("Add credit card").click();
  await input("Account name").fill("Rewards");
  await input("Card issuer").fill("Example Card");
  await input("Last four digits").fill("4321");
  await input("Opening amount owed (₹)").fill("0");
  await input("Credit limit (₹)").fill("125000");
  await btn("Save card").click();
  await expect(page.getByText("Credit limit: ₹1,25,000.00")).toBeVisible();
  await btn("Transactions").click();
  await btn("Add transaction").click();
  await input("Transaction date").fill("2025-04-01");
  await input("Amount (₹)").fill("250");
  await input("Description").fill("Market visit");
  await page
    .getByRole("dialog")
    .getByLabel("Category", { exact: true })
    .fill("Groceries");
  await btn("Split by category").click();
  await input("Category 2").fill("Shopping");
  const amounts = page.getByLabel("Split amount (₹)");
  await amounts.nth(0).fill("200");
  await amounts.nth(1).fill("60");
  await btn("Save transaction").click();
  await expect(page.getByText(/positive splits/)).toBeVisible();
  await amounts.nth(1).fill("50");
  await btn("Save transaction").click();
  await page.getByText("Market visit").click();
  await btn("Edit transaction").click();
  await input("Description").fill("Weekly shop");
  await btn("Save correction").click();
  await page.getByText("Weekly shop").click();
  await expect(page.getByText(/Reversal of/)).toBeVisible();
  await btn("Close").click();
  await input("Search").fill("no match");
  await expect(page.getByText(/No transactions match/)).toBeVisible();
  await btn("Clear filters").click();
  await btn("Import centre").click();
  const file = {
    name: "sample.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Date,Description,Amount,Balance\n02/04/2025,Deposit,1000,1750\n03/04/2025,Bus,-10,1741",
    ),
  };
  await page.locator("input[type=file]").setInputFiles(file);
  await btn("Read columns").click();
  await btn("Preview import").click();
  await expect(btn("Confirm import")).toBeDisabled();
  await expect(page.getByText(/Running balance does not match/)).toBeVisible();
  await page.getByRole("button", { name: /Bus.*Edit row/ }).click();
  await input("Balance").fill("1740");
  await btn("Recheck preview").click();
  await page.getByLabel(/Remember this mapping/).uncheck();
  await expect(btn("Confirm import")).toBeEnabled();
  await view(375, 812);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: "test-results/statement.png", fullPage: true });
  await btn("Confirm import").click();
  await expect(page.getByText("Imported 2 transactions")).toBeVisible();
  await btn("Import another file").click();
  await page.locator("input[type=file]").setInputFiles(file);
  await btn("Read columns").click();
  await expect(page.getByText(/Duplicate file/)).toBeVisible();
  await btn("Dashboard").click();
  await expect(page.getByText("₹1,740.00")).toBeVisible();
  await view(320, 700);
  await page.screenshot({
    path: "test-results/finance-phone.png",
    fullPage: true,
  });
  await view(1280, 900);
  await page.screenshot({ path: "test-results/finance.png", fullPage: true });
  await page.getByText("₹250.00", { exact: true }).first().click();
  await expect(page.getByText("Weekly shop")).toBeVisible();
  await btn("Dashboard").click();
  await btn("Privacy mode").click();
  await expect(page.getByText("₹1,740.00")).toHaveCount(0);
  await btn("Settings").click();
  await page.getByText("Encrypted backup", { exact: true }).click();
  const backup = page.locator(".backup input[type=password]");
  await backup.nth(0).fill(password);
  await backup.nth(1).fill(phrase);
  await backup.nth(2).fill(phrase);
  const downloading = page.waitForEvent("download");
  await btn("Download backup").click();
  const download = await downloading;
  const path = testInfo.outputPath("test.finora");
  await download.saveAs(path);
  await page.goto("http://127.0.0.1:3103/");
  await page.getByText("Restore a Finora backup").click();
  await page.locator("input[type=file]").setInputFiles(path);
  await backup.nth(0).fill(password);
  await backup.nth(1).fill(phrase);
  await backup.nth(2).fill(password);
  await btn("Restore profile").click();
  await expect(page.getByText("Welcome back")).toBeVisible();
  await page.locator("input[type=password]").fill(password);
  await btn("Unlock Finora").click();
  await btn("Privacy mode").click();
  await expect(page.getByText("₹1,740.00")).toBeVisible();
  await page.getByText("Bus", { exact: true }).click();
  await page.getByText(/sample.csv · Row 3/).click();
  await expect(page.locator("dd").last()).toContainText(
    "1741 · Corrected to 1740",
  );
  await btn("Reverse transaction").click();
  await input("Reason for reversal").fill("Entered twice");
  await btn("Confirm reversal").click();
  await expect(page.getByText("₹1,750.00")).toBeVisible();
  await btn("Transactions").click();
  await page.getByRole("combobox", { name: "Status" }).selectOption("reversed");
  await page.getByText("Bus", { exact: true }).click();
  await expect(page.getByText(/Entered twice/)).toBeVisible();
  await expect(btn("Edit transaction")).toHaveCount(0);
  expect(errors).toEqual([]);
});
