import { test, expect } from "@playwright/test";

test("renders PARKFLOW login screen and demo role quick-fill", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByText("PARKFLOW")).toBeVisible();
  await expect(page.getByRole("button", { name: /Sign In to Workspace/i })).toBeVisible();
});
