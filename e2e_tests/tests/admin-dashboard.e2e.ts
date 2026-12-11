import { test, expect } from "@playwright/test";
import { analyzeAccessibility, CleanupManager, createFixtureData } from "./helpers";
import { defaultUser, analysisConsultation } from "../fixtures";
import type { FixtureReference } from "../fixtures";

test.describe("Admin Dashboard - Dashboard Page", () => {
  const cleanupManager = new CleanupManager();
  let testData: FixtureReference = {};

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [analysisConsultation],
    });
    cleanupManager.add(testData);
  });

  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.goto("/admin");
    await page.waitForLoadState("networkidle");
  });

  test.describe("Consultation List", () => {
    test.beforeEach(async ({ page }) => {
      await page.locator('#consultations-consultation').getByRole('link', { name: 'Consultations' }).click();
      await page.waitForLoadState("networkidle");
      await expect(page).toHaveURL(/\/admin\/consultations\/consultation/);
      const consultationCount = await page.getByRole('link', { name: analysisConsultation.title, exact: true }).count();
      expect(consultationCount).toBe(1);
    });

    test("navigate to consultation details and assert metadata", async ({ page }) => {
      await page.getByRole('link', { name: analysisConsultation.title, exact: true }).first().click();
      await page.waitForLoadState("networkidle");
      await expect(page).toHaveURL(/\/admin\/consultations\/consultation\/.+/);

      await expect(page.getByRole('heading', { name: analysisConsultation.title })).toBeVisible();
      await expect(page.getByRole('textbox', { name: 'Title:' })).toHaveValue(analysisConsultation.title);

      const userList = page.getByLabel('Users:');
      await expect(userList).toBeVisible();
      const userListItems = await userList.locator('option').count();
      const numberOfTestUsers = 2;
      expect(userListItems).toBeGreaterThanOrEqual(numberOfTestUsers);

      await expect(userList.locator('option', { hasText: defaultUser.email })).toBeVisible();
    });
  });

  test("navigate to consultation list and attempt to clone", async ({ page }) => {
    await page.locator('#consultations-consultation').getByRole('link', { name: 'Consultations' }).click();
    await page.waitForLoadState("networkidle");
    await expect(page).toHaveURL(/\/admin\/consultations\/consultation/);

    const checkbox = page.getByRole('checkbox', { name: `Select this object for an action - ${analysisConsultation.title}` });
    await expect(checkbox).toBeVisible();
    await checkbox.check();
    await expect(checkbox).toBeChecked();

    const actionSelect = page.locator('select[name="action"]');
    await expect(actionSelect).toBeVisible();
    await actionSelect.selectOption('create_cloned_consultation');
    await expect(actionSelect).toHaveValue('create_cloned_consultation');

    const goButton = page.getByRole('button', { name: 'Run' });
    await expect(goButton).toBeVisible();
    await goButton.click();
    await page.waitForLoadState("networkidle");
    await expect(page).toHaveURL(/\/admin\/consultations\/consultation/);
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  })

  test.afterAll(async () => {
    await cleanupManager.cleanup();
  });
});

// The delete test is destructive so it gets its own fixture created and
// cleaned up per test, preventing it from affecting the read-only suite above.
test.describe("Admin Dashboard - Delete Consultation", () => {
  const cleanupManager = new CleanupManager();
  let testData: FixtureReference = {};

  test.beforeEach(async ({ request, page }) => {
    testData = await createFixtureData(request, {
      consultations: [analysisConsultation],
    });
    cleanupManager.add(testData);

    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await page.goto("/admin");
    await page.waitForLoadState("networkidle");
  });

  test("navigate to consultation list and attempt to delete", async ({ page }) => {
    await page.locator('#consultations-consultation').getByRole('link', { name: 'Consultations' }).click();
    await page.waitForLoadState("networkidle");
    await expect(page).toHaveURL(/\/admin\/consultations\/consultation/);

    const checkbox = page.getByRole('checkbox', { name: `Select this object for an action - ${analysisConsultation.title}` });
    await expect(checkbox).toBeVisible();
    await checkbox.check();
    await expect(checkbox).toBeChecked();

    const actionSelect = page.locator('select[name="action"]');
    await expect(actionSelect).toBeVisible();
    await actionSelect.selectOption('delete_selected');
    await expect(actionSelect).toHaveValue('delete_selected');

    const goButton = page.getByRole('button', { name: 'Run' });
    await expect(goButton).toBeVisible();
    await goButton.click();
    await page.waitForLoadState("networkidle");
    await expect(page).toHaveURL(/\/admin\/consultations\/consultation/);

    // This button has a special character in it, but that's just django, don't change it
    const confirmButton = page.getByRole('button', { name: 'Yes, I\u2019m sure' });
    await expect(confirmButton).toBeVisible();
    await confirmButton.click();
    await page.waitForLoadState("networkidle");
    await expect(page).toHaveURL(/\/admin\/consultations\/consultation/);

    const testConsultations = await page.getByRole('link', { name: analysisConsultation.title, exact: true }).count();
    expect(testConsultations).toBe(0);
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterEach(async () => {
    await cleanupManager.cleanup();
  });
});
