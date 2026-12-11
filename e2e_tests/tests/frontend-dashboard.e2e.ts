import { test, expect } from "@playwright/test";
import {
  analyzeAccessibility,
  createFixtureData,
  deleteFixtureData,
} from "./helpers";
import { analysisConsultation } from "../fixtures";
import type { FixtureReference } from "../fixtures";

test.describe("Dashboard Page", () => {
  let testData: FixtureReference = {};
  let consultationId: string;
  let questionIds: string[];

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [analysisConsultation],
    });
    consultationId = testData.consultation_ids![0];
    questionIds = testData.question_ids!;
  });

  test.beforeEach(async ({ page }) => {
    await page.goto(`/consultations/${consultationId}/dashboard`);
    await page.waitForLoadState("networkidle");
  });

  test("all question cards should show as links", async ({ page }) => {
    for (let questionId of questionIds) {
      const questionCard = page.getByTestId(`question-link-${questionId}`);
      await expect(questionCard.first()).toBeVisible();

      const questionCardCount = await questionCard.count();
      
      expect(questionCardCount).toBe(1);
    }
  });

  test("metric counts should be as expected", async ({ page }) => {
    // Dashboard excludes demographic questions from the questions list and
    // counts a hybrid's closed sibling as its own question.
    const numberOfQuestions = "4";
    // Answers metric is the sum of response counts across dashboard questions,
    // the hybrid's closed sibling included. For this fixture that is 23.
    const numberOfAnswers = "23";

    const questionOnPage = page.getByTestId("metric-count-questions");
    await expect (questionOnPage).toBeVisible();
    await expect (questionOnPage).toHaveText(numberOfQuestions);

    const answersOnPage = page.getByTestId("metric-count-answers");
    await expect (answersOnPage).toBeVisible();
    await expect (answersOnPage).toHaveText(numberOfAnswers);

    // demographic info is more complicated to work out, and is fixed to a size of 2 in fixture setup
    const demographicsOnPage = page.getByTestId("metric-count-demographics");
    await expect (demographicsOnPage).toBeVisible();
    await expect (demographicsOnPage).toHaveText("2");

    const demographicSummaries = page.getByTestId("demographics-metrics-summary");
    await expect (demographicSummaries).toHaveCount(2);

    // assertion here is based on a snapshot of what is displayed
    // it will need updating if we change the fixture data
    const ageGroup = page.getByText("age_group 18-35 2 40% 36-50 2");
    await expect (ageGroup).toHaveCount(1);

    const country = page.getByText("nation England 2 40% Northern");
    await expect (country).toHaveCount(1);
  });

  test("favourited questions should appear in favourites section", async ({ page }) => {
    for (let questionId of questionIds) {
      const questionFavouriteButton = page.getByTestId(`favourite-button-${questionId}`);
      await expect(questionFavouriteButton.first()).toBeVisible();
      const favouriteButtonCount = await questionFavouriteButton.count();
      expect(favouriteButtonCount).toBe(1);

      await questionFavouriteButton.click();

      await page.waitForLoadState("networkidle");

      const questionSection = page
      .getByTestId("favourite-questions-section")
      .filter({ has: page.getByTestId(`favourite-button-${questionId}`)});

      await expect (questionSection).toHaveCount(1);
    }
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterAll(async () => {
    await deleteFixtureData(testData);
  });
});
