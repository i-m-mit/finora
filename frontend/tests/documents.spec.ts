import { test, expect } from "@playwright/test";

test("vault, PDF preview, overlapping evidence, undo and reprocessing", async ({
  page,
  context,
}) => {
  test.setTimeout(70000);
  page.setDefaultTimeout(7000);
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("request", (r) => {
    if (
      !r.url().startsWith("http://127.0.0.1:3104/") &&
      !r.url().startsWith("data:")
    )
      problems.push("Request outside workspace");
  });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const input = (name: string) => page.getByLabel(name, { exact: true });
  const view = async (width: number) => {
    await page.setViewportSize({ width, height: 880 });
    await expect
      .poll(() =>
        page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      )
      .toBe(true);
  };
  const fixture = await context.newPage();
  await fixture.setContent(
    "<pre>Statement period: 01/04/2025 to 30/04/2025\nDate Description Amount Balance\n02/04/2025 Coffee -10.00 990.00</pre>",
  );
  const pdf = await fixture.pdf({ margin: { top: "1cm", left: "1cm" } });
  await fixture.close();
  await page.goto("http://127.0.0.1:3104/");
  await input("Full name").fill("Synthetic Test");
  await page.getByLabel("Default financial year").selectOption("FY_2025_26");
  await button("Continue").click();
  await button("Skip for now").click();
  for (const i of [0, 1])
    await page
      .locator("input[type=password]")
      .nth(i)
      .fill("Private synthetic phrase");
  await button("Create workspace").click();
  await button("Add bank account").click();
  for (const [label, val] of Object.entries({
    "Account name": "Everyday",
    "Bank name": "Example Bank",
    "Last four digits": "1234",
    "Opening balance (₹)": "1000",
  }))
    await input(label).fill(val);
  await button("Save account").click();
  await expect(page.getByText("₹1,000.00")).toBeVisible();
  await button("Import centre").click();
  await button("Document vault").click();
  await expect(page.getByText("No documents here")).toBeVisible();
  await button("Add document").click();
  await input("Display name").fill("April activity");
  await input("Document month").fill("2025-04");
  await page
    .getByRole("dialog")
    .getByRole("combobox", { name: "Account" })
    .selectOption("1");
  await page.locator("dialog input[type=file]").setInputFiles({
    name: "april.pdf",
    mimeType: "application/pdf",
    buffer: pdf,
  });
  await button("Save document").click();
  await button("Preview").click();
  await button("Show page").click();
  await expect(page.getByAltText("Document page")).toBeVisible();
  await button("Zoom in").click();
  await page.screenshot({ path: "test-results/pdf-preview.png" });
  await button("Fit to width").click();
  await button("Close").click();
  const download = page.waitForEvent("download");
  await button("Download original").click();
  expect((await download).suggestedFilename()).toBe("april.pdf");
  await button("Rename").click();
  await input("Display name").fill("April bank statement");
  await button("Confirm rename").click();
  await expect(page.getByText(/April bank statement · v1/)).toBeVisible();
  await button("Process as statement").click();
  await button("Read columns").click();
  await expect(input("Statement through")).toHaveValue("2025-04-30");
  await button("Preview import").click();
  await expect(button("Confirm import")).toBeDisabled();
  await page.getByLabel(/I checked the extracted/).check();
  await button("Recheck preview").click();
  await button("Confirm import").click();
  await expect(page.getByText("Imported 1 transaction")).toBeVisible();
  await button("Coverage").click();
  await expect(page.getByText("Covered", { exact: true })).toBeVisible();
  await view(320);
  await page.screenshot({ path: "test-results/coverage.png", fullPage: true });
  await button("Statement").click();
  await page.locator("input[type=file]").setInputFiles({
    name: "overlap.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Date,Description,Amount,Balance\n02/04/2025,Coffee,-10,990\n03/04/2025,Tea,-20,970",
    ),
  });
  await button("Read columns").click();
  await button("Preview import").click();
  await expect(page.getByText(/1 linked to existing/)).toBeVisible();
  await button("Confirm import").click();
  await expect(page.getByText("Imported 1 transaction")).toBeVisible();
  await button("Document vault").click();
  await input("Search documents").fill("April bank");
  await expect(button("Undo import")).toHaveCount(1);
  await view(375);
  await page.screenshot({ path: "test-results/vault.png", fullPage: true });
  await button("Import details").click();
  await page.getByRole("button", { name: /View transaction/ }).click();
  await expect(page.getByText(/Clearing:Review|Unknown ·/)).toBeVisible();
  await button("Close").click();
  await button("Undo import").click();
  await input("Reason").fill("Superseded statement");
  await page.getByLabel(/I understand/).check();
  await button("Confirm undo import").click();
  await expect(page.getByText(/Transactions reversed: 0/)).toBeVisible();
  await button("Reprocess statement").click();
  await button("Read columns").click();
  await button("Preview import").click();
  await page.getByLabel(/I checked the extracted/).check();
  await button("Recheck preview").click();
  await button("Confirm import").click();
  await expect(page.getByText("Imported 0 transactions")).toBeVisible();
  await view(1280);
  await button("Document vault").click();
  await input("Search documents").fill("April bank");
  await button("New version").click();
  await page.locator("dialog input[type=file]").setInputFiles({
    name: "updated.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("Date,Description,Amount\n04/04/2025,Ticket,-30"),
  });
  await button("Save document").click();
  await expect(page.getByText(/April bank statement · v2/)).toBeVisible();
  await button("Delete").first().click();
  await page.getByLabel(/I understand/).check();
  await button("Confirm delete").click();
  await expect(page.getByText("No documents here")).toBeVisible();
  await page.getByLabel("Deleted items").check();
  await button("Restore").first().click();
  await button("Confirm restore").click();
  await button("Dashboard").click();
  await expect(page.getByText("₹970.00")).toBeVisible();
  expect(problems).toEqual([]);
});
