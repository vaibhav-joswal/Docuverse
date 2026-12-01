import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";

const screenshotDirectory = process.env.DOCUMIND_SCREENSHOTS;
async function capture(page: import("@playwright/test").Page, file: string) {
  if (!screenshotDirectory) return;
  await mkdir(screenshotDirectory, { recursive: true });
  await page.screenshot({ path: resolve(screenshotDirectory, file), fullPage: true, animations: "disabled" });
}

test("demo, multi-file upload, source-grounded chat, reports, history and privacy", async ({ page, browser }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Find answers in your documents." })).toBeVisible();
  await capture(page, "01-landing.png");
  await page.getByRole("button", { name: "Open demo workspace" }).click();
  await expect(page.getByRole("heading", { name: "Water Research Demo" })).toBeVisible();
  const upload = page.getByLabel("Upload documents");
  await upload.setInputFiles([
    { name: "Harbor Study.txt", mimeType: "text/plain", buffer: Buffer.from("The Harbor Study budget was $29,000. The team sampled the harbor.") },
    { name: "River Study.txt", mimeType: "text/plain", buffer: Buffer.from("The River Study budget was $37,000. The team sampled the river.") },
  ]);
  await expect(page.getByLabel("Select Harbor Study.txt")).toBeEnabled();
  await expect(page.getByLabel("Select River Study.txt")).toBeEnabled();
  await capture(page, "02-sources.png");
  await page.getByLabel("Select Harbor Study.txt").check();
  await page.getByLabel("Select River Study.txt").check();
  await page.getByLabel("Analysis mode").selectOption("compare");
  const prompt = "Compare the Harbor Study and River Study budgets.";
  await page.getByRole("textbox", { name: "Ask a question" }).fill(prompt);
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.locator(".markdown")).toContainText("$29,000");
  await expect(page.locator(".markdown")).toContainText("$37,000");
  await capture(page, "03-cited-comparison.png");
  const firstSource = page.getByRole("button", { name: /Source \d+: Harbor Study.txt/ }).first();
  await firstSource.click();
  await expect(page.getByRole("heading", { name: "Document preview" })).toBeVisible();
  await expect(page.locator(".preview-passage.highlight")).toContainText("$29,000");
  await capture(page, "04-passage-preview.png");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF", exact: true }).click();
  expect((await download).suggestedFilename()).toBe("documind-report.pdf");
  await page.reload();
  await expect(page.locator(".markdown")).toContainText("$29,000");
  await page.getByRole("button", { name: "Evaluation" }).click();
  await expect(page.getByRole("heading", { name: "Retrieval evaluation" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "FAISS dense baseline" })).toBeVisible();
  await capture(page, "05-evaluation.png");
  await page.getByRole("button", { name: "Close", exact: true }).click();
  await page.getByRole("button", { name: "New conversation" }).click();
  await page.getByLabel("Analysis mode").selectOption("report");
  await page.getByRole("textbox", { name: "Ask a question" }).fill("Write a research report on the water studies.");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.locator(".markdown")).toContainText(/field lab|coastal|harbor|river/i);
  await expect(page.getByRole("button", { name: /Source \d+:/ }).first()).toBeVisible();
  const markdown = page.waitForEvent("download");
  await page.getByRole("button", { name: "Markdown", exact: true }).click();
  expect((await markdown).suggestedFilename()).toBe("documind-report.md");

  const visitor = await browser.newContext();
  const anonymous = await visitor.request.get(new URL("/api/workspaces", page.url()).toString());
  expect(anonymous.status()).toBe(401);
  await visitor.close();
});

test("mobile workspace keeps the source drawer and theme controls usable", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Open demo workspace" }).click();
  await expect(page.getByRole("heading", { name: "Water Research Demo" })).toBeVisible();
  await page.getByRole("button", { name: "Open documents" }).click();
  await expect(page.getByRole("button", { name: /Add documents/ }).first()).toBeVisible();
  await page.getByRole("button", { name: "Close side panel" }).click();
  await page.getByRole("button", { name: "Use dark mode" }).click();
  await expect(page.getByRole("button", { name: "Use light mode" })).toBeVisible();
  await capture(page, "06-mobile-dark.png");
});

test("mobile landing stays within the viewport and the sign-in dialog restores focus", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const signIn = page.getByRole("button", { name: "Sign in", exact: true });
  await expect(signIn).toBeVisible();
  const overflows = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflows).toBe(false);
  await capture(page, "07-mobile-landing.png");
  await signIn.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Sign in" });
  await expect(dialog.getByRole("textbox", { name: "Email" })).toBeFocused();
  for (let index = 0; index < 6; index++) {
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate(element => element.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(signIn).toBeFocused();
});
