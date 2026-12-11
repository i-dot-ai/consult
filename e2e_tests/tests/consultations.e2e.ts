import { test, expect } from "@playwright/test";
import { analyzeAccessibility, CleanupManager, createFixtureData, getDataSetupV2Enabled } from "./helpers";
import { getConsultationId, getFirstConsultationLink } from "./navigation";
import {
  openQuestion,
  setupConsultation,
  signOffConsultation,
} from "../fixtures";
import type { FixtureReference } from "../fixtures";

test.describe("Consultations - List Page", () => {
  const cleanupManager = new CleanupManager();
  let testData: FixtureReference = {};

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [setupConsultation, signOffConsultation],
    });
    cleanupManager.add(testData);
  });

  test.beforeEach(async ({ page }) => {
    await page.goto("/consultations");
    await page.waitForLoadState("networkidle");
  });

  test("displays consultations user has been added to", async ({ page }) => {
    // Check the page heading
    await expect(
      page.getByRole("heading", { name: /Consultations/i }),
    ).toBeVisible();

    // Check that at least one consultation is displayed
    const consultationItems = page
      .locator('[data-testid="consultation-item"]')
      .or(page.locator("article"))
      .or(page.locator('a[href*="/consultations/"]'));

    // Verify at least one consultation exists
    const count = await consultationItems.count();
    expect(count).toBeGreaterThan(0);
    await expect(consultationItems.first()).toBeVisible();

    // Check for the specific dummy consultations (may have multiple matches)
    await expect(page.getByText(setupConsultation.title).first()).toBeVisible();
    await expect(
      page.getByText(signOffConsultation.title).first(),
    ).toBeVisible();
  });

  test("can navigate to a consultation detail page", async ({ page }) => {
    // Find first valid consultation link
    const result = await getFirstConsultationLink(page);
    expect(result).toBeTruthy();

    await result!.link.click();

    // Verify we navigated to a consultation detail page (could be root or a subpage)
    await expect(page).toHaveURL(new RegExp(`/consultations/[^/]+`));
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterAll(async () => {
    await cleanupManager.cleanup();
  });
});

test.describe("Consultations - Detail/Dashboard Page", () => {
  const cleanupManager = new CleanupManager();
  let testData: FixtureReference = {};
  let consultationId: string;

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [setupConsultation],
    });
    cleanupManager.add(testData);
  });

  test.beforeEach(async ({ page }) => {
    // Navigate to consultations list
    await page.goto("/consultations");
    await page.waitForLoadState("networkidle");

    // Navigate to first consultation
    const result = await getFirstConsultationLink(page);
    expect(result).toBeTruthy();

    consultationId = getConsultationId(result!.href)!;
    await result!.link.click();
    await page.waitForLoadState("networkidle");
  });

  test("consultation dashboard displays key metrics and questions", async ({
    page,
  }) => {
    // If Key Metrics is displayed, it means V2 is disabled
    const keyMetricsFound = await page.getByText("Key Metrics").isVisible();

    if (!keyMetricsFound) {
      // V2 page is on display
      const titleCount = await page.getByText(setupConsultation.title).count();
      expect(titleCount).toBeGreaterThanOrEqual(1);

      await expect(page.getByRole("button", { name: " Rename" })).toBeVisible();
      await expect(page.getByRole("button", { name: " Delete" })).toBeVisible();

      await expect(page.getByText("This consultation", { exact: true })).toBeVisible();
    } else {
      // V1 page is on display
      // Check for key dashboard elements
      // 1. Search functionality should be present
      const searchInput = page.locator("#search-input");
      await expect(searchInput).toBeVisible();

      // 2. Section headings should be present
      await expect(
        page.getByRole("heading", { name: /All consultation questions/i }),
      ).toBeVisible();

      // 3. Question cards should be displayed - dummy data has 3 questions per consultation
      const questionCards = page.locator('[data-testid="question-icon"]');
      const questionCount = await questionCards.count();
      expect(questionCount).toBeGreaterThanOrEqual(3);

      // 4. Check for metrics section showing questions
      const metricsText = await page.textContent("body");
      expect(metricsText).toMatch(/\d+ questions?/);

      // 5. Check for specific question text from dummy data
      await expect(page.getByText(openQuestion.text)).toBeVisible();

      // 6. Check for response counts (the longest question has 10 responses)
      await expect(page.getByText(/10 responses/i).first()).toBeVisible();
    }
  });

  test("can navigate to evaluation page from consultation", async ({
    page,
  }) => {
    // Look for a link to the evaluation page
    const evalLink = page
      .locator(`a[href*="/evaluations/${consultationId}/questions"]`)
      .or(page.getByRole("link", { name: /questions/i }))
      .or(page.getByRole("link", { name: /evaluation/i }));

    // If the link exists, click it
    if ((await evalLink.count()) > 0) {
      await evalLink.first().click();
      await expect(page).toHaveURL(
        new RegExp(`/evaluations/${consultationId}/questions`),
      );
    }
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterAll(async () => {
    await cleanupManager.cleanup();
  });
});

test.describe("Consultations - Evaluation Page", () => {
  const cleanupManager = new CleanupManager();
  let consultationId: string;
  let testData: FixtureReference = {};

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [setupConsultation],
    });
    cleanupManager.add(testData);
  });

  test.beforeEach(async ({ page }) => {
    // First navigate to consultations list
    await page.goto("/consultations");
    await page.waitForLoadState("networkidle");

    // Get first consultation
    const result = await getFirstConsultationLink(page);
    expect(result).toBeTruthy();
    consultationId = getConsultationId(result!.href)!;

    // Navigate directly to evaluation page
    await page.goto(`/evaluations/${consultationId}/questions`);
    await page.waitForLoadState("networkidle");
  });

  test("evaluation page displays all questions", async ({ page }) => {
    // Verify we're on the evaluation page
    await expect(page).toHaveURL(new RegExp(`/evaluations/.+/questions`));

    // Check for the page heading
    await expect(
      page.getByRole("heading", { name: /free text questions/i }),
    ).toBeVisible();

    // Check that the form with questions exists
    const form = page.locator("form");
    await expect(form).toBeVisible();

    // Check for "Show next" buttons - dummy data has 2 free text questions (Q1 and Q4)
    const showNextButtons = page.getByRole("button", { name: /show next/i });
    const buttonCount = await showNextButtons.count();
    expect(buttonCount).toBeGreaterThanOrEqual(2);

    // Check for specific question text
    await expect(page.getByText(openQuestion.text).first()).toBeVisible();

    // Check for percentage reviewed text
    await expect(page.getByText(/reviewed/i).first()).toBeVisible();
  });

  test("can click on a question from evaluation page", async ({ page }) => {
    // Find and click on first question link
    const questionLink = page
      .locator('a[href*="/responses/"]')
      .or(page.locator('a[href*="/questions/"]'))
      .first();

    if ((await questionLink.count()) > 0) {
      await questionLink.click();

      // Should navigate to a question detail page
      await expect(page).toHaveURL(
        new RegExp(`/(consultations|evaluations)/.+/(responses|questions)/.+`),
      );
    }
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterAll(async () => {
    await cleanupManager.cleanup();
  });
});
