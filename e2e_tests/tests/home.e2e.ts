import { test, expect } from "@playwright/test";
import { analyzeAccessibility } from "./helpers";


test("get started link", async ({ page }) => {
  await page.goto("/");

  const getInvolvedButtons = await page
    .getByRole("link", { name: "Get involved" })
    .all();

  getInvolvedButtons.at(0)!.click();

  await expect(
    page.getByRole("heading", { name: "Get involved" }),
  ).toBeVisible();
});

test("has title", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle(/Consult/);
});

test("access cookie is set when page loads", async ({ page }) => {
  await page.goto("/");
  
  const cookies = await page.context().cookies();
  const accessCookie = cookies.find(cookie => cookie.name === "accessToken");
  
  expect(accessCookie).toBeDefined();
});

test("has accessible color contrast", async ({ page }) => {
  await page.goto("/");

  const result = await analyzeAccessibility(page);
  expect(result.violations).toEqual([]);
})
