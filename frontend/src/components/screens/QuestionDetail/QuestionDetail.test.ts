import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { render, screen, waitFor } from "@testing-library/svelte";

import QuestionDetail from "./QuestionDetail.svelte";
import fetchMock from "fetch-mock";
import { queryClient } from "../../../global/queryClient";
import { mockRoute } from "../../../global/utils";
import {
  responses,
  CONSULTATION_ID,
  mocks,
  v2Mocks,
  v2Responses,
  QUESTION_ID,
} from "./mocks";
import userEvent from "@testing-library/user-event";
import { demoFilters, multiAnswerFilters } from "../../../global/state.svelte";
import { getApiQuestionResponsesUrl } from "../../../global/routes";

const setupMocks = () => {
  Object.values(mocks).forEach((mock) => mockRoute(mock));
};

const clearMocks = () => {
  fetchMock.unmockGlobal();
  fetchMock.removeRoutes();
  queryClient.resetQueries();
};

describe("QuestionDetail", () => {
  beforeEach(() => {
    // Vitest loads PUBLIC_* vars from the repo .env files — pin the flag off
    // explicitly so this suite exercises the v1 data sources.
    process.env.PUBLIC_DATA_SETUP_V2_ENABLED = "false";
  });

  afterEach(() => {
    delete process.env.PUBLIC_DATA_SETUP_V2_ENABLED;
    multiAnswerFilters.reset();
    demoFilters.reset();
    clearMocks();
  });

  it("should render question", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });
    await waitFor(() => {
      expect(
        screen.getByText(mocks.questionMock.body.question_text, {
          exact: false,
        }),
      ).toBeInTheDocument();
    });
  });

  it.each(mocks.themesMock.body().themes.filter((theme) => theme.count > 0))(
    "should render matched themes",
    async (theme) => {
      setupMocks();

      render(QuestionDetail, {
        consultationId: CONSULTATION_ID,
        questionId: QUESTION_ID,
      });
      await waitFor(() => {
        expect(screen.getByText(theme.name)).toBeInTheDocument();
        expect(screen.getByText(theme.description)).toBeInTheDocument();
      });
    },
  );

  it.each(mocks.themesMock.body().themes.filter((theme) => theme.count === 0))(
    "should not render unmatched themes initially",
    async (theme) => {
      setupMocks();

      render(QuestionDetail, {
        consultationId: CONSULTATION_ID,
        questionId: QUESTION_ID,
      });
      await waitFor(() => {
        expect(screen.queryByText(theme.name)).not.toBeInTheDocument();
        expect(screen.queryByText(theme.description)).not.toBeInTheDocument();
      });
    },
  );

  it.each(mocks.themesMock.body().themes.filter((theme) => theme.count === 0))(
    "should render unmatched themes if toggled on",
    async (theme) => {
      setupMocks();

      render(QuestionDetail, {
        consultationId: CONSULTATION_ID,
        questionId: QUESTION_ID,
      });

      const user = userEvent.setup();
      await user.click(screen.getByLabelText(/Show \d+ unmatched themes/));

      await waitFor(() => {
        expect(screen.getByText(theme.name)).toBeInTheDocument();
      });
    },
  );

  it.each([
    ...new Set(
      responses.reduce(
        (acc, curr) => [...acc, ...(curr.multiple_choice_answer || [])],
        [] as Array<string>,
      ),
    ),
  ] as string[])("should render multi answers", async (multiAnswer) => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });
    await waitFor(() => {
      expect(screen.getByText(multiAnswer)).toBeInTheDocument();
    });
  });

  it("renders responses section after loading", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    // page loaded
    await waitFor(() => {
      expect(
        screen.getByText(mocks.questionMock.body.question_text, {
          exact: false,
        }),
      ).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByText("Free Text Responses")).toBeInTheDocument();
    });
  });

  it.each(
    responses.filter((response) => Boolean(response.free_text_answer_text)),
  )("renders all responses", async (response) => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    await waitFor(() => {
      expect(
        screen.getByText(response.free_text_answer_text),
      ).toBeInTheDocument();
    });
  });

  it("adds/removes theme filter when buttons are clicked", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    // page loaded
    await waitFor(() => {
      expect(screen.getByText("Standardized framework")).toBeInTheDocument();
    });

    const themeButton = screen.getByRole("button", {
      name: /Standardized framework/,
    });
    const user = userEvent.setup();

    await user.click(themeButton);

    await waitFor(() => {
      expect(screen.getByText("Filtered")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Standardized framework/ }),
      ).toHaveAttribute("aria-pressed", "true");
    });

    await user.click(themeButton);

    await waitFor(() => {
      expect(screen.queryByText("Filtered")).not.toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Standardized framework/ }),
      ).toHaveAttribute("aria-pressed", "false");
    });
  });

  it("hybrid question uses correct counts for each section", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    await waitFor(() => {
      expect(
        screen.getByText(mocks.questionMock.body.question_text, {
          exact: false,
        }),
      ).toBeInTheDocument();
    });

    // Top header shows total_response_count (250)
    expect(
      screen.getByText(
        `${mocks.questionMock.body.total_response_count} responses`,
      ),
    ).toBeInTheDocument();

    // Multi-choice section uses multi_choice_response_count
    expect(
      screen.getByText(
        `${mocks.questionMock.body.multi_choice_response_count} responses`,
      ),
    ).toBeInTheDocument();

    // Theme percentages use free_text_response_count (100) as denominator (62/100 = 62%)
    await waitFor(() => {
      expect(screen.getByText("62%")).toBeInTheDocument();
    });
  });

  it("sorts themes by count descending with generic themes pinned to bottom", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    await waitFor(() => {
      expect(screen.getByText("Standardized framework")).toBeInTheDocument();
    });

    const expectedOrder = [
      "Standardized framework",
      "Test Theme",
      "No Reason Given",
      "Other",
    ];

    const themeElements = expectedOrder.map((name) => screen.getByText(name));

    for (let i = 0; i < themeElements.length - 1; i++) {
      expect(
        themeElements[i].compareDocumentPosition(themeElements[i + 1]) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    }
  });

  it("marks loaded responses as read in a single bulk request when loading more", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    const loadMoreButton = await screen.findByRole("button", {
      name: /load more/i,
    });

    const user = userEvent.setup();
    await user.click(loadMoreButton);

    await waitFor(() => {
      const bulkCalls = fetchMock.callHistory
        .calls()
        .filter((call) => call.url.includes("mark-read-bulk"));
      expect(bulkCalls).toHaveLength(1);
    });

    const [bulkCall] = fetchMock.callHistory
      .calls()
      .filter((call) => call.url.includes("mark-read-bulk"));
    const sentResponseIds = JSON.parse(
      bulkCall.options.body as string,
    ).response_ids;

    // Every sent ID is unique (no response is marked twice in one request)...
    expect(new Set(sentResponseIds).size).toBe(sentResponseIds.length);
    // ...and the first loaded response is among them.
    expect(sentResponseIds).toContain(responses[0].id);
  });

  it("does not resend responses already marked as read on a later load more", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    const loadMoreButton = await screen.findByRole("button", {
      name: /load more/i,
    });

    const user = userEvent.setup();

    // First click marks the currently loaded responses.
    await user.click(loadMoreButton);
    await waitFor(() => {
      const bulkCalls = fetchMock.callHistory
        .calls()
        .filter((call) => call.url.includes("mark-read-bulk"));
      expect(bulkCalls).toHaveLength(1);
    });

    // Second click loads the same (already-marked) responses, so nothing new is sent.
    await user.click(loadMoreButton);
    await waitFor(() => {
      expect(screen.getByText("Free Text Responses")).toBeInTheDocument();
    });

    const bulkCalls = fetchMock.callHistory
      .calls()
      .filter((call) => call.url.includes("mark-read-bulk"));
    expect(bulkCalls).toHaveLength(1);
  });

  it("sends each selected answer and demographic as its own query parameter", async () => {
    setupMocks();
    multiAnswerFilters.update("Yes, with changes");
    multiAnswerFilters.update("No");
    demoFilters.update("region:North, East");

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    await waitFor(() => {
      const responsesCalls = fetchMock.callHistory
        .calls()
        .filter((call) =>
          call.url.includes(
            getApiQuestionResponsesUrl(CONSULTATION_ID, QUESTION_ID),
          ),
        );
      expect(responsesCalls.map((call) => call.url)).toContainEqual(
        expect.stringContaining(
          "answers=Yes%2C+with+changes&answers=No&demographic_answers=region%3ANorth%2C+East",
        ),
      );
    });
  });

  it("displays toggles specific to filtering free text responses", async () => {
    setupMocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
    });

    await waitFor(() => {
      expect(
        screen.getByRole("switch", { name: /evidence rich/i }),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("switch", { name: /unread/i }),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("switch", { name: /flagged/i }),
      ).toBeInTheDocument();
    });
  });
});

describe("QuestionDetail (V2 flag enabled)", () => {
  beforeEach(() => {
    process.env.PUBLIC_DATA_SETUP_V2_ENABLED = "true";
  });

  afterEach(() => {
    delete process.env.PUBLIC_DATA_SETUP_V2_ENABLED;
    multiAnswerFilters.reset();
    demoFilters.reset();
    clearMocks();
  });

  const setupV2Mocks = () => {
    Object.values({ ...mocks, ...v2Mocks }).forEach((mock) => mockRoute(mock));
  };

  it("renders the question and responses served by the v2 API", async () => {
    setupV2Mocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
      isV2: true,
    });

    await waitFor(() => {
      expect(
        screen.getByText(v2Mocks.questionV2Mock.body.text, { exact: false }),
      ).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Free Text Responses")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(v2Responses[0].text)).toBeInTheDocument();
    });
  });

  it("sends bulk mark-read calls against the v2 endpoint", async () => {
    setupV2Mocks();

    render(QuestionDetail, {
      consultationId: CONSULTATION_ID,
      questionId: QUESTION_ID,
      isV2: true,
    });

    const loadMoreButton = await screen.findByRole("button", {
      name: /load more/i,
    });
    const user = userEvent.setup();
    await user.click(loadMoreButton);

    await waitFor(() => {
      const v2BulkCalls = fetchMock.callHistory
        .calls()
        .filter(
          (call) =>
            call.url.includes("/api/v2") && call.url.includes("mark-read-bulk"),
        );
      expect(v2BulkCalls).toHaveLength(1);
    });
  });
});
