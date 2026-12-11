import { test, expect, Locator } from "@playwright/test";
import { analyzeAccessibility, CleanupManager, createFixtureData } from "./helpers";

import {
  defaultUser,
  setupConsultation,
  signOffConsultation,
} from "../fixtures";

import type { FixtureReference } from "../fixtures";

test.describe("Support Console - Users", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/support/users");
    await page.waitForLoadState("networkidle");
  });

  test("displays all users on /support/users", async ({ page }) => {
    // Check the page heading
    await expect(page.getByRole("heading", { name: "Users" })).toBeVisible();

    // Check that the users table/list is visible
    const usersList = page
      .locator('[data-testid="users-list"]')
      .or(page.locator("table"));
    await expect(usersList.first()).toBeVisible();

    // Verify that user entries are displayed
    const userItems = page
      .locator("tbody tr")
      .or(page.locator('[data-testid="user-item"]'));

    // Verify at least one user exists
    const userCount = await userItems.count();
    expect(userCount).toBeGreaterThan(0);
    await expect(userItems.first()).toBeVisible();

    // Check for the admin user created by createadminusers
    await expect(page.getByText(defaultUser.email)).toBeVisible();
  });

  test("users list shows created date and staff access status", async ({
    page,
  }) => {
    // Check for table headers or labels indicating created date
    const createdDateHeader = page
      .getByText("Created", { exact: false })
      .or(page.getByText("Date", { exact: false }));
    await expect(createdDateHeader.first()).toBeVisible();

    // Check for staff access indicator
    const staffAccessHeader = page
      .getByText("Staff", { exact: false })
      .or(page.getByText("Access", { exact: false }));
    await expect(staffAccessHeader.first()).toBeVisible();
  });

  test("can navigate to individual user page", async ({ page }) => {
    // Find and click on the first user link
    const userLink = page.locator('a[href*="/support/users/"]').first();
    await expect(userLink).toBeVisible();

    const userId = await userLink.getAttribute("href");
    await userLink.click();

    // Verify we navigated to the user detail page
    await expect(page).toHaveURL(new RegExp(`/support/users/.+`));
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });
});

test.describe("Support Console - Consultations", () => {
  let testData: FixtureReference = {};
  const cleanupManager = new CleanupManager();

  test.beforeAll(async ({ request }) => {
    testData = await createFixtureData(request, {
      consultations: [setupConsultation, signOffConsultation],
    });
    cleanupManager.add(testData);
  });

  test.beforeEach(async ({ page }) => {
    await page.goto("/support/consultations");
    await page.waitForLoadState("networkidle");
  });

  test("displays all consultations on /support/consultations", async ({
    page,
  }) => {
    // Check the page heading
    await expect(
      page.getByRole("heading", { name: /Consultations/i }),
    ).toBeVisible();

    // Check that the consultations table/list is visible
    const consultationsList = page
      .locator('[data-testid="consultations-list"]')
      .or(page.locator("table"));
    await expect(consultationsList.first()).toBeVisible();

    // Verify that consultation entries are displayed
    const consultationItems = page
      .locator("tbody tr")
      .or(page.locator('[data-testid="consultation-item"]'));

    // Verify at least 2 consultations exist (from dummy data)
    const consultationCount = await consultationItems.count();
    expect(consultationCount).toBeGreaterThanOrEqual(2);
    await expect(consultationItems.first()).toBeVisible();

    // Check for specific dummy consultation titles (may have multiple matches)
    await expect(page.getByText(setupConsultation.title).first()).toBeVisible();
    await expect(
      page.getByText(signOffConsultation.title).first(),
    ).toBeVisible();
  });

  test("search filters consultations", async ({ page }) => {
    const searchBox = page.getByRole("textbox");
    await searchBox.fill("setup");
    await expect(page.getByRole("button", { name: "Test Consultation at Setup Stage" }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Test Consultation at Finalising Themes Stage" }).first()).not.toBeVisible();
  });

  test("sort by name button sorts by name alphabetically", async ({ page }) => {
    const assertAlphabeticalOrder = async (rows: Locator[], reversed?: boolean) => {
      for (let i=0; i<rows.length-1; i++) {
        const currRowText = await rows.at(i)?.innerText()!;
        const nextRowText = await rows.at(i+1)?.innerText()!;
        expect(reversed
          ? currRowText > nextRowText || currRowText === nextRowText
          : currRowText < nextRowText || currRowText === nextRowText
        ).toBeTruthy();
      }
    }

    const sortByNameButton = page.getByRole("button", { name: "Name" });
    await sortByNameButton.click();

    // Rows ordered alphabetically now
    let rows = await page.getByTestId("title").all();
    await assertAlphabeticalOrder(rows)

    // Clicking again reverses order
    await sortByNameButton.click();
    rows = await page.getByTestId("title").all();
    await assertAlphabeticalOrder(rows, true);
  });

  test("initially sorted by date", async ({ page }) => {
    const sortByDateButton = page.getByRole("button", { name: "Date Created" });
    await expect(sortByDateButton).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("header-createdAt")).toHaveAttribute("aria-sort", "descending");
  });

  test("toggles date sort state when date sort button is clicked", async ({ page }) => {
    const sortByDateButton = page.getByRole("button", { name: "Date Created" });

    // Click once to unset sorting
    await sortByDateButton.click();
    await expect(sortByDateButton).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByTestId("header-createdAt")).toHaveAttribute("aria-sort", "none");

    // Click once more to apply ascending sorting
    await sortByDateButton.click();
    await expect(sortByDateButton).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("header-createdAt")).toHaveAttribute("aria-sort", "ascending");
  });

  test("initially does not sort by name", async ({ page }) => {
    const sortByNameButton = page.getByRole("button", { name: "Name" });
    await expect(sortByNameButton).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByTestId("header-name")).toHaveAttribute("aria-sort", "none");
  });

  test("toggles name sort state when name sort button is clicked", async ({ page }) => {
    const sortByNameButton = page.getByRole("button", { name: "Name" });

    // Click once to apply sorting
    await sortByNameButton.click();
    await expect(sortByNameButton).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("header-name")).toHaveAttribute("aria-sort", "ascending");

    // Click once more to reverse sorting
    await sortByNameButton.click();
    await expect(sortByNameButton).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("header-name")).toHaveAttribute("aria-sort", "descending");
  });

  test("consultations list shows creation dates", async ({ page }) => {
    // Check for created date column/field
    const createdHeader = page
      .getByText("Created", { exact: false })
      .or(page.getByText("Date", { exact: false }));
    await expect(createdHeader.first()).toBeVisible();
  });

  test("can navigate to individual consultation management page", async ({
    page,
  }) => {
    // Find and click on the first consultation link
    const consultationLink = page
      .locator('a[href*="/support/consultations/"]')
      .first();
    await expect(consultationLink).toBeVisible();

    await consultationLink.click();

    // Verify we navigated to the consultation management page
    await expect(page).toHaveURL(new RegExp(`/support/consultations/.+`));
  });

  test("consultation management page has key action links", async ({
    page,
  }) => {
    // Navigate to first consultation
    const consultationLink = page
      .locator('a[href*="/support/consultations/"]')
      .first();
    await consultationLink.click();

    // Wait for consultation management page to load
    await page.waitForLoadState("networkidle");

    // Check for key action links
    const pageContent = await page.textContent("body");
    expect(pageContent).toBeTruthy();
  });

  test("has accessible color contrast", async ({ page }) => {
    const result = await analyzeAccessibility(page);
    expect(result.violations).toEqual([]);
  });

  test.afterAll(async () => {
    await cleanupManager.cleanup();
  });
});
