import { afterEach, describe, expect, it, vi } from "vitest";
import {
  formatDate,
  formatTimeDeltaText,
  getDataSetupV2Enabled,
  getDataSetupActiveUrl,
  getEnv,
  getEnvironment,
  getRelease,
  getPercentage,
  getTimeDeltaInMinutes,
  toTitleCase,
} from "./utils";

vi.unmock("./utils");

describe("getPercentage", () => {
  it("correctly calculates percentages", () => {
    const result = getPercentage(100, 1000);
    expect(result).toEqual(10);
  });
  it("correctly calculates when partial value is negative", () => {
    const result = getPercentage(-100, 1000);
    expect(result).toEqual(-10);
  });
  it("correctly calculates when both values are negative", () => {
    const result = getPercentage(-100, -1000);
    expect(result).toEqual(10);
  });
  it("returns 0 if partial value is 0", () => {
    const result = getPercentage(0, 1000);
    expect(result).toEqual(0);
  });
  it("returns 0 if total value is 0", () => {
    const result = getPercentage(10, 0);
    expect(result).toEqual(0);
  });
  it("returns 0 if both values are 0", () => {
    const result = getPercentage(0, 0);
    expect(result).toEqual(0);
  });
  it("rounds to one decimal place by default", () => {
    expect(getPercentage(1, 3)).toEqual(33.3);
  });
  it("rounds to the decimal places asked for", () => {
    expect(getPercentage(1, 3, 0)).toEqual(33);
    expect(getPercentage(1, 3, 2)).toEqual(33.33);
  });
});

describe("toTitleCase", () => {
  it("converts to title case", () => {
    expect(toTitleCase("test string")).toEqual("Test String");
  });
  it("removes hyphens", () => {
    expect(toTitleCase("test-string")).toEqual("Test String");
  });
  it("handles empty strings", () => {
    expect(toTitleCase("")).toEqual("");
  });
});

describe("getEnv", () => {
  const originalEnv = process.env.PUBLIC_ENVIRONMENT;

  afterEach(() => {
    process.env.PUBLIC_ENVIRONMENT = originalEnv;
  });

  it("returns environment from process.env.PUBLIC_ENVIRONMENT", () => {
    process.env.PUBLIC_ENVIRONMENT = "dev";
    expect(getEnv()).toEqual("dev");
  });

  it("returns environment for prod", () => {
    process.env.PUBLIC_ENVIRONMENT = "prod";
    expect(getEnv()).toEqual("prod");
  });

  it("returns environment for local", () => {
    process.env.PUBLIC_ENVIRONMENT = "local";
    expect(getEnv()).toEqual("local");
  });

  it("throws error when PUBLIC_ENVIRONMENT is not set", () => {
    delete process.env.PUBLIC_ENVIRONMENT;
    expect(() => getEnv()).toThrow(
      "PUBLIC_ENVIRONMENT environment variable is not set",
    );
  });
});

describe("getDataSetupV2Enabled", () => {
  const original = process.env.PUBLIC_DATA_SETUP_V2_ENABLED;

  afterEach(() => {
    if (original === undefined) {
      delete process.env.PUBLIC_DATA_SETUP_V2_ENABLED;
    } else {
      process.env.PUBLIC_DATA_SETUP_V2_ENABLED = original;
    }
  });

  it("is true when the flag is 'true'", () => {
    process.env.PUBLIC_DATA_SETUP_V2_ENABLED = "true";
    expect(getDataSetupV2Enabled()).toBe(true);
  });

  it("is false when the flag is 'false'", () => {
    process.env.PUBLIC_DATA_SETUP_V2_ENABLED = "false";
    expect(getDataSetupV2Enabled()).toBe(false);
  });

  it("is true when the flag is unset", () => {
    delete process.env.PUBLIC_DATA_SETUP_V2_ENABLED;
    expect(getDataSetupV2Enabled()).toBe(true);
  });
});

describe("getDataSetupActiveUrl", () => {
  const consultationId = "0fcec582-0af0-42ee-9482-9894abe64e1b";

  it("returns overview for not_started and viewed_overview", () => {
    expect(getDataSetupActiveUrl(consultationId, "not_started")).toEqual(
      `/consultations/${consultationId}/data-upload`,
    );
    expect(getDataSetupActiveUrl(consultationId, "viewed_overview")).toEqual(
      `/consultations/${consultationId}/data-upload`,
    );
  });

  it("returns overview when status is undefined", () => {
    expect(getDataSetupActiveUrl(consultationId, undefined)).toEqual(
      `/consultations/${consultationId}/data-upload`,
    );
  });

  it("returns select provider for viewed_provider", () => {
    expect(getDataSetupActiveUrl(consultationId, "viewed_provider")).toEqual(
      `/consultations/${consultationId}/data-upload/select-provider`,
    );
  });

  it("returns checks for viewed_checklist", () => {
    expect(getDataSetupActiveUrl(consultationId, "viewed_checklist")).toEqual(
      `/consultations/${consultationId}/data-upload/checks`,
    );
  });

  it("returns upload-file for viewed_upload", () => {
    expect(getDataSetupActiveUrl(consultationId, "viewed_upload")).toEqual(
      `/consultations/${consultationId}/data-upload/upload-file`,
    );
  });

  it("returns delete-questions for pending_questions", () => {
    expect(getDataSetupActiveUrl(consultationId, "pending_questions")).toEqual(
      `/consultations/${consultationId}/data-upload/delete-questions`,
    );
  });

  it("returns charts-and-filters for pending_demographics", () => {
    expect(
      getDataSetupActiveUrl(consultationId, "pending_demographics"),
    ).toEqual(
      `/consultations/${consultationId}/data-upload/charts-and-filters`,
    );
  });
});

describe("getEnvironment", () => {
  const originalEnv = process.env.PUBLIC_ENVIRONMENT;

  afterEach(() => {
    if (originalEnv === undefined) {
      delete process.env.PUBLIC_ENVIRONMENT;
    } else {
      process.env.PUBLIC_ENVIRONMENT = originalEnv;
    }
  });

  it("returns environment from process.env.PUBLIC_ENVIRONMENT", () => {
    process.env.PUBLIC_ENVIRONMENT = "prod";
    expect(getEnvironment()).toEqual("prod");
  });

  it("returns undefined when PUBLIC_ENVIRONMENT is not set", () => {
    delete process.env.PUBLIC_ENVIRONMENT;
    expect(getEnvironment()).toBeUndefined();
  });
});

describe("getRelease", () => {
  const originalRelease = process.env.SENTRY_RELEASE;

  afterEach(() => {
    if (originalRelease === undefined) {
      delete process.env.SENTRY_RELEASE;
    } else {
      process.env.SENTRY_RELEASE = originalRelease;
    }
  });

  it("returns the release from process.env.SENTRY_RELEASE", () => {
    process.env.SENTRY_RELEASE = "abc1234";
    expect(getRelease()).toEqual("abc1234");
  });

  it("returns undefined when SENTRY_RELEASE is not set", () => {
    delete process.env.SENTRY_RELEASE;
    expect(getRelease()).toBeUndefined();
  });
});

describe("formatDate", () => {
  it("formats ISO date string to en-GB long date and short time", () => {
    const dateStr = "2024-01-01T15:30:00Z";

    expect(formatDate(dateStr)).toBe("1 January 2024 at 15:30");
  });

  it("handles invalid date strings", () => {
    const dateStr = "not-a-date";

    expect(formatDate(dateStr)).toBe("Invalid Date");
  });
});

describe("formatTimeDelta", () => {
  it("returns correct text for zero and negative minutes", () => {
    expect(formatTimeDeltaText(0)).toEqual("a moment");
    expect(formatTimeDeltaText(-10)).toEqual("a moment");
  });

  it("returns correct text for minutes", () => {
    expect(formatTimeDeltaText(1)).toEqual("1 minute");
    expect(formatTimeDeltaText(2)).toEqual("2 minutes");
    expect(formatTimeDeltaText(10)).toEqual("10 minutes");
  });

  it("return correct text for less than hour", () => {
    expect(formatTimeDeltaText(30)).toEqual("less than an hour");
    expect(formatTimeDeltaText(40)).toEqual("less than an hour");
  });

  it("return correct text for hours", () => {
    expect(formatTimeDeltaText(60)).toEqual("1 hour");
    expect(formatTimeDeltaText(60 * 2)).toEqual("2 hours");
    expect(formatTimeDeltaText(60 * 2)).toEqual("2 hours");
  });

  it("return correct text for days", () => {
    expect(formatTimeDeltaText(60 * 24)).toEqual("1 day");
    expect(formatTimeDeltaText(60 * 24 * 2)).toEqual("2 days");
    expect(formatTimeDeltaText(60 * 24 * 3)).toEqual("3 days");
  });

  it("return correct text for months", () => {
    expect(formatTimeDeltaText(60 * 24 * 30)).toEqual("1 month");
    expect(formatTimeDeltaText(60 * 24 * 30 * 2)).toEqual("2 months");
    expect(formatTimeDeltaText(60 * 24 * 30 * 10)).toEqual("10 months");
  });

  it("return correct text for years", () => {
    expect(formatTimeDeltaText(60 * 24 * 30 * 12)).toEqual("1 year");
    expect(formatTimeDeltaText(60 * 24 * 30 * 12 * 2)).toEqual("2 years");
  });
});

describe("getTimeDeltaInMinutes", () => {
  it("calculates 1 minute ago", () => {
    const now = new Date();

    const MINUTE_IN_MILLISECONDS = 60 * 1000;
    const minuteDelta = getTimeDeltaInMinutes(
      now,
      new Date(now.getTime() - MINUTE_IN_MILLISECONDS),
    );
    expect(minuteDelta).toEqual(1);
  });

  it("calculates 1 year ago", () => {
    const now = new Date();

    const YEAR_IN_MILLISECONDS = 1000 * 60 * 24 * 30 * 12;
    const MINUTES_IN_YEAR = 24 * 30 * 12;
    const yearDalte = getTimeDeltaInMinutes(
      now,
      new Date(now.getTime() - YEAR_IN_MILLISECONDS),
    );
    expect(yearDalte).toEqual(MINUTES_IN_YEAR);
  });
});
