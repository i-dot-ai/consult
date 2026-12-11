import { test, expect } from "@playwright/test";
import {
  createFixtureData,
  deleteFixtureData,
  analyzeAccessibility,
} from "./helpers";
import { analysisConsultation, hybridQuestion } from "../fixtures";
import type { FixtureReference } from "../fixtures";

test.describe("Demographic Detail Page", () => {
  let testData: FixtureReference = {};
  let consultationId: string;

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [analysisConsultation],
    });
  });

  test.beforeEach(async ({ page }) => {
    consultationId = testData.consultation_ids![0];

    await page.goto(`/consultations/${consultationId}/dashboard`);
    await page.waitForLoadState("networkidle");

    const demographicButton = page.getByRole("button", { name: "View All" })

    await demographicButton.click()
    await page.waitForLoadState("networkidle");
  });

  test("page navigation and title should display correctly", async ({ page }) => {
    const titleText = page.getByRole("heading", { name: "Detailed Consultation Analysis" });
    await expect(titleText).toBeVisible();

    const backButton = page.getByTestId("back-button");
    await expect(backButton).toBeVisible();
    await backButton.click()

    await expect(page).toHaveURL(/\/consultations\/.*/);
  });

  test("demographics summaries should have expected text", async ({ page }) => {
    // assertion here is based on a snapshot of what is displayed
    // it will need updating if we change the fixture data

    const ageGroup = page.getByTestId('metrics-summary-age_group');
    await expect(ageGroup).toBeVisible();

    const ageGroupText = ageGroup.getByTestId('panel-component');
    await expect (ageGroupText).toHaveText("age_group 18-35 2 40% 36-50 2 40% 51-65 1 20%  ", );

    const nation = page.getByTestId('metrics-summary-nation');
    await expect(nation).toBeVisible();

    const nationText = nation.getByTestId('panel-component');
    await expect (nationText).toHaveText("nation England 2 40% Northern Ireland 1 20% Scotland 1 20% Wales 1 20%  ");
  });

  test("demographic chart item should not strikethrough on click", async ({ page }) => {
    const yesItemText = page.getByTestId('chart-legend-item-container-Yes');
    await expect(yesItemText).not.toContainClass("line-through");

    const yesItemClickable = page.getByTestId('chart-legend-item-static-Yes');
    await yesItemClickable.click();
    
    await expect(yesItemText).not.toContainClass("line-through");
  });

  test("demographic chart has expected labels", async ({ page }) => {
    // The hybrid's answers are charted on its closed sibling; an option nobody
    // selected is not an answer, so it has no legend entry.
    const q1Text = page.locator(`#legend-id${hybridQuestion.closed_question!.number}`);
    await expect(q1Text).toHaveText("Don't know16.7%(1)No33.3%(2)Yes50%(3)");

    const q3Text = page.locator("#legend-id3");
    await expect(q3Text).toHaveText("Cost-effectiveness20%(2)Design30%(3)Durability30%(3)Sustainability20%(2)");
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterAll(async () => {
    await deleteFixtureData(testData);
  });
});
