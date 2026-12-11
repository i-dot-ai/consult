import fetchMock from "fetch-mock";

import { match, pathToRegexp } from "path-to-regexp";

import { createRawSnippet } from "svelte";

import type { Mock } from "./types";
import {
  getApiConsultationV2Url,
  getConsultationViewUrl,
  getDataUploadChartsAndFiltersUrl,
  getDataUploadChecksUrl,
  getDataUploadDeleteQuestionsUrl,
  getDataUploadFileUploadUrl,
  getDataUploadReviewQuestionsUrl,
  getDataUploadSelectProviderUrl,
  getDataUploadUrl,
} from "./routes";
import {
  surveyImportStatuses,
  type ConsultationV2,
  type SurveyImportStatus,
} from "./queries/consultations/types";
import { fetchBackendApi } from "./api";
import type { AstroGlobal } from "astro";
import type { StagesSidebarItem } from "../components/StagesSidebar/StagesSidebar.svelte";
import OpenInNew from "../components/svg/material/OpenInNew.svelte";

export const getEnvironment = (): string | undefined => {
  if (typeof process !== "undefined" && process.env?.PUBLIC_ENVIRONMENT) {
    return process.env.PUBLIC_ENVIRONMENT;
  }

  return import.meta.env.PUBLIC_ENVIRONMENT || undefined;
};

export const getEnv = (): string => {
  const env = getEnvironment();
  if (env) {
    return env;
  }

  throw new Error(
    "PUBLIC_ENVIRONMENT environment variable is not set. This is required for the application to function.",
  );
};

export const getRelease = (): string | undefined => {
  if (typeof process !== "undefined" && process.env?.SENTRY_RELEASE) {
    return process.env.SENTRY_RELEASE;
  }

  return import.meta.env.SENTRY_RELEASE || undefined;
};

export const getBackendUrl = (): string => {
  // Try runtime environment variable first (for server-side)
  if (typeof process !== "undefined" && process.env?.BACKEND_URL) {
    return process.env.BACKEND_URL;
  }

  // Fall back to build-time public env var (for client-side)
  const backendUrl = import.meta.env.PUBLIC_BACKEND_URL;
  if (backendUrl) {
    return backendUrl;
  }

  throw new Error(
    "BACKEND_URL environment variable is not set. This is required for the application to function.",
  );
};

export const getClientId = (): string => {
  // Try runtime environment variable first (for server-side)
  if (
    typeof process !== "undefined" &&
    process.env?.PUBLIC_INTERNAL_ACCESS_CLIENT_ID
  ) {
    return process.env.PUBLIC_INTERNAL_ACCESS_CLIENT_ID;
  }

  // Fall back to build-time public env var (for client-side)
  const client_id = import.meta.env.PUBLIC_INTERNAL_ACCESS_CLIENT_ID;
  if (client_id) {
    return client_id;
  }

  throw new Error(
    "PUBLIC_INTERNAL_ACCESS_CLIENT_ID environment variable is not set. This is required for the application to function.",
  );
};

export const getLangfuseUrl = (): string => {
  if (typeof process !== "undefined" && process.env?.PUBLIC_LANGFUSE_URL) {
    return process.env.PUBLIC_LANGFUSE_URL;
  }

  const langfuseUrl = import.meta.env.PUBLIC_LANGFUSE_URL;
  if (langfuseUrl) {
    return langfuseUrl;
  }

  return "/";
};

export const getHomepageUrl = (): string => {
  if (typeof process !== "undefined" && process.env?.PUBLIC_HOMEPAGE_URL) {
    return process.env.PUBLIC_HOMEPAGE_URL;
  }

  const homepageUrl = import.meta.env.PUBLIC_HOMEPAGE_URL;
  if (homepageUrl) {
    return homepageUrl;
  }

  return "/";
};

export const getDataSetupV2Enabled = (): boolean => {
  let flag;
  try {
    flag = import.meta.env.PUBLIC_DATA_SETUP_V2_ENABLED;
  } catch {
    flag = process.env?.PUBLIC_DATA_SETUP_V2_ENABLED;
  }

  // Default to enabling data setup v2 if it's not explicitly disabled
  if (typeof flag === "undefined") {
    return true;
  }

  return flag === "true";
};

export function assertSurveyImportState(
  astroContext: AstroGlobal,
  consultation?: ConsultationV2,
  currentPage?:
    | "review-questions"
    | "delete-questions"
    | "upload-file"
    | "overview"
    | "select-provider"
    | "charts-and-filters",
) {
  if (!consultation || !astroContext) {
    return;
  }

  // if survey import has concluded one way or another
  if (
    consultation.stage !== "setup" ||
    consultation.survey_import_status === "import_complete" ||
    consultation.survey_import_status === "import_failed"
  ) {
    return astroContext.redirect(getConsultationViewUrl(consultation.id || ""));
  }

  // ensure a data source (provider) is selected
  if (
    !consultation.data_source &&
    currentPage !== "overview" &&
    currentPage !== "select-provider"
  ) {
    return astroContext.redirect(
      getDataUploadSelectProviderUrl(consultation.id),
    );
  }

  // redirect away if on question review but import status is not pending questions
  if (
    (currentPage === "delete-questions" ||
      currentPage === "review-questions" ||
      currentPage === "charts-and-filters") &&
    consultation?.survey_import_status !== "pending_questions" &&
    consultation?.survey_import_status !== "pending_demographics"
  ) {
    return astroContext.redirect(getConsultationViewUrl(consultation.id || ""));
  }

  // redirect accordingly on upload file step to avoid repeated uploads
  if (currentPage === "upload-file") {
    if (consultation?.survey_import_status === "file_uploading") {
      return astroContext.redirect(
        getConsultationViewUrl(consultation.id || ""),
      );
    }
    if (consultation?.survey_import_status === "pending_questions") {
      return astroContext.redirect(
        getDataUploadDeleteQuestionsUrl(consultation.id || ""),
      );
    }
    if (consultation?.survey_import_status === "pending_demographics") {
      return astroContext.redirect(
        getDataUploadChartsAndFiltersUrl(consultation.id || ""),
      );
    }
  }
}

export async function setSurveyImportStatus(
  astroContext: AstroGlobal,
  consultationId: string,
  newStatus: SurveyImportStatus,
  currentStatus?: SurveyImportStatus,
) {
  if (currentStatus) {
    const currentStatusIndex = surveyImportStatuses.indexOf(currentStatus);
    const newStatusIndex = surveyImportStatuses.indexOf(newStatus);

    if (newStatusIndex <= currentStatusIndex) {
      return;
    }
  }

  await fetchBackendApi(
    astroContext,
    getApiConsultationV2Url(consultationId || ""),
    {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        survey_import_status: newStatus,
      }),
    },
  );
}

export function getDataSetupActiveUrl(
  consultationId: string,
  surveyImportStatus?: SurveyImportStatus,
) {
  if (
    surveyImportStatus === "not_started" ||
    surveyImportStatus === "viewed_overview"
  ) {
    return getDataUploadUrl(consultationId);
  }
  if (surveyImportStatus === "viewed_provider") {
    return getDataUploadSelectProviderUrl(consultationId);
  }
  if (surveyImportStatus === "viewed_checklist") {
    return getDataUploadChecksUrl(consultationId);
  }
  if (surveyImportStatus === "viewed_upload") {
    return getDataUploadFileUploadUrl(consultationId);
  }
  if (surveyImportStatus === "pending_questions") {
    return getDataUploadDeleteQuestionsUrl(consultationId);
  }
  if (surveyImportStatus === "pending_demographics") {
    return getDataUploadChartsAndFiltersUrl(consultationId);
  }
  return getDataUploadUrl(consultationId);
}

export const applyHighlight = (
  fullText: string,
  matchedText: string,
): string => {
  if (!matchedText) {
    return fullText;
  }
  const regex = new RegExp(matchedText, "gi");
  return fullText.replace(
    regex,
    (match) => `<span class="bg-warning-light-80">${match}</span>`,
  );
};

export const getPercentage = (
  partialValue: number,
  totalValue: number,
  decimalPlaces: number = 1,
): number => {
  if (!totalValue) {
    return 0;
  }
  const percentage = (partialValue / totalValue) * 100;
  const scale = 10 ** decimalPlaces;

  return Math.round(percentage * scale) / scale;
};

export const toTitleCase = (text: string): string => {
  return text
    .replace("-", " ")
    .replace(
      /\w\S*/g,
      (text) => text.charAt(0).toUpperCase() + text.substring(1).toLowerCase(),
    );
};

export function paginateArray<T>(arr: T[] | undefined, size: number): T[][] {
  if (!arr || arr.length === 0) {
    return [];
  }
  return arr.reduce((acc: T[][], curr, i) => {
    const index = Math.floor(i / size);
    const page = acc[index] || (acc[index] = []);
    page.push(curr);

    return acc;
  }, []);
}

export const formatDate = (dateStr: string) => {
  const date = new Date(dateStr);
  return date.toLocaleString("en-GB", {
    dateStyle: "long",
    timeStyle: "short",
  });
};

export const isKeyPressed = (
  event: KeyboardEvent,
  possibleValues: (string | number)[],
) => {
  const eventKey = event.key || event.code || event.keyCode;
  return possibleValues.includes(eventKey);
};

export const handleEnterOrSpacePress = (
  event: KeyboardEvent,
  callback: () => void,
) => {
  const isEnter = isKeyPressed(event, ["Enter", "Return", 13]);
  const isSpace = isKeyPressed(event, [" ", "Spacebar", 32]);

  // Enter or Space pressed
  if (isEnter || isSpace) {
    event.preventDefault();
    callback();
  }
};
export const handleEscKeyPress = (
  event: KeyboardEvent,
  callback: () => void,
) => {
  // Esc key pressed
  if (isKeyPressed(event, ["Escape", "Esc", 27])) {
    event.preventDefault();
    callback();
  }
};
export const getTimeDeltaInMinutes = (
  laterDate: Date,
  earlierDate: Date,
): number => {
  const MILLISECONDS_PER_MINUTE = 60000;
  const delta = laterDate.getTime() - earlierDate.getTime();
  if (delta === 0) {
    return 0;
  }
  return Math.floor(delta / MILLISECONDS_PER_MINUTE);
};

export const formatTimeDeltaText = (minutes: number): string => {
  const MINUTES_IN_HALF_HOUR = 30;
  const MINUTES_IN_HOUR = MINUTES_IN_HALF_HOUR * 2;
  const MINUTES_IN_DAY = MINUTES_IN_HOUR * 24;
  const MINUTES_IN_MONTH = MINUTES_IN_DAY * 30;
  const MINUTES_IN_YEAR = MINUTES_IN_MONTH * 12;

  // Exceptional cases
  if (minutes >= MINUTES_IN_HALF_HOUR && minutes < MINUTES_IN_HOUR) {
    return `less than an hour`;
  }
  if (minutes < 1) {
    return `a moment`;
  }

  let value: number = minutes;
  let unit: "minute" | "hour" | "day" | "month" | "year" = "minute";

  if (minutes < MINUTES_IN_HOUR) {
    value = minutes;
    unit = "minute";
  } else if (minutes >= MINUTES_IN_HOUR && minutes < MINUTES_IN_DAY) {
    value = minutes / MINUTES_IN_HOUR;
    unit = "hour";
  } else if (minutes >= MINUTES_IN_DAY && minutes < MINUTES_IN_MONTH) {
    value = minutes / MINUTES_IN_DAY;
    unit = "day";
  } else if (minutes >= MINUTES_IN_MONTH && minutes < MINUTES_IN_YEAR) {
    value = minutes / MINUTES_IN_MONTH;
    unit = "month";
  } else if (minutes >= MINUTES_IN_YEAR) {
    value = minutes / MINUTES_IN_YEAR;
    unit = "year";
  }
  return `${Math.floor(value)} ${unit}${value > 1 ? "s" : ""}`;
};

export const derandomize = (
  container: HTMLElement,
  attrs: string[],
  newValue = "fixed-value",
) => {
  // Replaces randomly generated attribute values with fixed values
  // to allow consistent snapshot testing

  attrs.forEach((attr) => {
    container
      .querySelectorAll(`*[${attr}]`)
      .forEach((el) => el.setAttribute(attr, newValue));
  });
};

export function debounce<T extends (...args: unknown[]) => void>(
  callback: T,
  delay: number,
) {
  let timeoutId: ReturnType<typeof setTimeout> | null = null;

  return (...args: Parameters<T>) => {
    if (timeoutId !== null) {
      clearTimeout(timeoutId);
    }

    timeoutId = setTimeout(() => {
      timeoutId = null;
      callback(...args);
    }, delay);
  };
}

export function makeSnippet(str: string, wrapDiv: boolean | undefined = true) {
  return createRawSnippet(() => ({
    render: () => (wrapDiv ? `<div>${str}</div>` : str),
  }));
}

export function mockRoute(mock: Mock) {
  fetchMock.mockGlobal().route(
    {
      // @ts-expect-error: fetch-mock type not up to date
      url: mock.regexp ? pathToRegexp(mock.regexp).regexp : mock.url,
      method: mock.method || "GET",
    },
    ({ url, options }) => {
      let params;
      if (mock.regexp) {
        const matcher = match(mock.regexp);
        const results = matcher(url) as { params: unknown };
        params = results.params;
      }

      const enhancedOptions = {
        ...options,
        url: url,
        params: params,
      };

      // TODO: Remove callback as body
      // as function can cover same use cases
      if (mock.callback) {
        mock.callback(enhancedOptions);
      }

      if (mock.throws) {
        throw mock.throws;
      }

      if (typeof mock.body === "function") {
        return new Response(JSON.stringify(mock.body(enhancedOptions)), {
          status: mock.status || 200,
        });
      }

      return new Response(mock.body ? JSON.stringify(mock.body) : null, {
        status: mock.status || 200,
      });
    },
  );
}

export function buildStagesSidebarItems(
  variant: "surveyImportSteps" | "consultationStages",
  consultation: ConsultationV2,
  step?:
    | "selectProvider"
    | "checks"
    | "uploadFile"
    | "deleteQuestions"
    | "reviewQuestions"
    | "chartsAndFilters",
): StagesSidebarItem[] {
  if (variant === "surveyImportSteps") {
    const exportResponsesStatus =
      step === "selectProvider" ? "current" : "done";
    const checksStatus =
      step === "checks"
        ? "current"
        : step === "selectProvider"
          ? "future"
          : "done";
    const uploadFileStatus =
      step === "uploadFile"
        ? "current"
        : step === "selectProvider" || step === "checks"
          ? "future"
          : "done";
    const deleteQuestionStatus =
      step === "deleteQuestions"
        ? "current"
        : step === "reviewQuestions" || step === "chartsAndFilters"
          ? "done"
          : "future";
    const reviewQuestionStatus =
      step === "reviewQuestions"
        ? "current"
        : step === "chartsAndFilters"
          ? "done"
          : "future";
    const chartsAndFiltersStatus =
      step === "chartsAndFilters" ? "current" : "future";

    return [
      {
        text: "Export the responses (happens outside Consult)",
        status: exportResponsesStatus,
        Icon: OpenInNew,
        url: consultation
          ? getDataUploadSelectProviderUrl(consultation.id)
          : undefined,
      },
      {
        text: "Prepare your file (happens outside Consult)",
        status: checksStatus,
        Icon: OpenInNew,
        url: consultation ? getDataUploadChecksUrl(consultation.id) : undefined,
      },
      {
        text: "Upload your file",
        status: uploadFileStatus,
        url: consultation ? getDataUploadUrl(consultation.id) : undefined,
      },
      {
        text: "Delete questions",
        status: deleteQuestionStatus,
        url: consultation
          ? getDataUploadDeleteQuestionsUrl(consultation.id)
          : undefined,
      },
      {
        text: "Review your questions",
        status: reviewQuestionStatus,
        url: consultation
          ? getDataUploadReviewQuestionsUrl(consultation.id)
          : undefined,
      },
      {
        text: "Set up your charts and filters",
        status: chartsAndFiltersStatus,
        url: consultation
          ? getDataUploadChartsAndFiltersUrl(consultation.id)
          : undefined,
      },
    ];
  } else if (variant === "consultationStages") {
    const dataSetupStatus = consultation.stage === "setup" ? "current" : "done";
    const findingThemesStatus =
      consultation.running_job === "find-themes"
        ? "current"
        : consultation.stage === "setup"
          ? "future"
          : "done";
    const finalisingThemesStatus =
      consultation.stage === "finalising_themes"
        ? "current"
        : consultation.stage === "setup" ||
            consultation.running_job === "find-themes"
          ? "future"
          : "done";
    const assigningThemesStatus =
      consultation.running_job === "assign-themes"
        ? "current"
        : consultation.stage === "analysis"
          ? "done"
          : "future";
    const analysisStatus =
      consultation.stage === "analysis" ? "current" : "future";

    return [
      { text: "Data set-up", status: dataSetupStatus },
      { text: "Finding themes", status: findingThemesStatus },
      { text: "Finalising themes", status: finalisingThemesStatus },
      { text: "Assigning themes", status: assigningThemesStatus },
      { text: "Analysis", status: analysisStatus },
    ];
  } else {
    return [];
  }
}
