import { test, expect } from "@playwright/test";
import {
  analyzeAccessibility,
  createFixtureData,
  deleteFixtureData,
} from "./helpers";
import { signedOffConsultation } from "../fixtures";
import type { FixtureReference } from "../fixtures";

test.describe("Signed Off Themes", () => {
  let testData: FixtureReference = {};
  let consultationId: string;
  let questionIds: string[];

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [signedOffConsultation],
    });
    consultationId = testData.consultation_ids![0];
    questionIds = testData.question_ids!;
  });

  test.afterAll(async () => {
    await deleteFixtureData(testData);
  });

  test("all questions should display signed off status", async ({ page }) => {
    expect(questionIds).toHaveLength(3);

    await page.goto(`/consultations/${consultationId}/finalising-themes`);
    await page.waitForLoadState("networkidle");

    // Each hybrid is an open question plus its closed sibling
    await expect(page.getByTestId("question-card")).toHaveCount(6);
  });

  [
    { count: 2, names: ["Quality Standards", "Consumer Protection"] },
    { count: 2, names: ["Industry Impact", "Market Competition"] },
    { count: 3, names: ["Implementation Timeline", "Compliance Costs", "Regional Variations"] },
  ].forEach((expectedThemes, index) => {
    test(`should display signed off pill for question ${index + 1}`, async ({ page }) => {
      await page.goto(
        `/consultations/${consultationId}/finalising-themes/${questionIds[index]}`
      );
      await page.waitForLoadState("networkidle");

      for (const themeName of expectedThemes.names) {
        await expect(page.getByText(themeName).first()).toBeVisible();
      }

      await expect(page.getByTestId("themes-finalised-pill")).toHaveCount(1);

      if (index === 0) {
        await expect(page.getByTestId("themes-finalised-pill")).toBeVisible();
        await expect(page.getByRole("heading", { name: "Selected Themes" })).toBeVisible();
      }
    });
  });

  test("consultation should be in analysis stage", async ({ page }) => {
    await page.goto(`/consultations/${consultationId}/dashboard`);
    await page.waitForLoadState("networkidle");

    await expect(page.getByText(signedOffConsultation.title).first()).toBeVisible();
    // Dashboard excludes demographic questions on v2 and shows each hybrid's closed sibling.
    await expect(page.getByTestId("question-card")).toHaveCount(6);
  });

  test("has accessible color contrast", async ({ page }) => {
    await page.goto(`/consultations/${consultationId}/finalising-themes`);
    await page.waitForLoadState("networkidle");

    let result;
    result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);

    await page.goto(
        `/consultations/${consultationId}/finalising-themes/${questionIds[0]}`
      );
    await page.waitForLoadState("networkidle");

    result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });
});
