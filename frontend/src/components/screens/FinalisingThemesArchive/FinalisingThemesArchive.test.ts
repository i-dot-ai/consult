import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/svelte";

import FinalisingThemesArchive from "./FinalisingThemesArchive.svelte";
import fetchMock from "fetch-mock";
import { queryClient } from "../../../global/queryClient";
import { mockRoute } from "../../../global/utils";
import {
  CONSULTATION_ID,
  consultationMock,
  consultationMockWithRunningJob,
  consultationUpdateMock,
  questionsAllSignedOffMock,
  questionsMock,
} from "./mocks";
import userEvent from "@testing-library/user-event";
import {
  getApiAssignThemesV2Url,
  getApiConsultationV2Url,
  getApiQuestionsV2Url,
} from "../../../global/routes";

const RUNNING_JOB_ALERT =
  "We are currently processing theme assignment for this consultation. This may take a while.";

const mocks = {
  consultationMock,
  consultationUpdateMock,
  questionsMock,
};

function setupMocks() {
  Object.values(mocks).forEach((mock) => mockRoute(mock));
}
function clearMocks() {
  fetchMock.unmockGlobal();
  fetchMock.removeRoutes();
  queryClient.resetQueries();
}

describe("FinalisingThemesArchive", () => {
  beforeEach(() => {
    clearMocks();
    // Vitest loads PUBLIC_* vars from the repo .env files — pin the flag off
    // explicitly so this suite exercises the v1 data sources.
    process.env.PUBLIC_DATA_SETUP_V2_ENABLED = "false";
  });

  it.each(questionsMock.body.results)(
    "should render questions",
    async (question) => {
      setupMocks();

      render(FinalisingThemesArchive, {
        consultationId: CONSULTATION_ID,
      });

      await waitFor(() => {
        expect(
          screen.getByText(question.question_text, { exact: false }),
        ).toBeInTheDocument();
      });
    },
  );

  it("should display signed off tag if questions are signed off", async () => {
    mockRoute(consultationMock);
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getAllByText("Signed off").length).toEqual(
        questionsAllSignedOffMock.body.results.length,
      );
    });
  });

  it("should trigger assignment if confirm button is pressed", async () => {
    const mockedUpdate = {
      ...consultationUpdateMock,
      body: vi.fn(),
    };
    mockRoute(consultationMock);
    mockRoute(questionsAllSignedOffMock);
    mockRoute(mockedUpdate);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getAllByText("Signed off").length).toBeGreaterThan(0);
    });

    const confirmButton = screen.getByRole("button", {
      name: "Confirm and Proceed to Assignment",
    });
    const user = userEvent.setup();

    await user.click(confirmButton);

    await waitFor(() => {
      expect(screen.getByText("Confirm AI Assignment")).toBeInTheDocument();
    });

    const modalConfirmButton = screen.getByRole("button", {
      name: "Yes, Start AI Assignment",
    });
    await user.click(modalConfirmButton);

    await waitFor(() => {
      expect(mockedUpdate.body).toHaveBeenCalled();
    });
  });

  it("should trigger assignment through the v2 endpoint", async () => {
    process.env.PUBLIC_DATA_SETUP_V2_ENABLED = "true";
    const mockedUpdate = {
      url: getApiAssignThemesV2Url(CONSULTATION_ID),
      method: "POST",
      body: vi.fn(),
    };
    mockRoute({
      url: getApiConsultationV2Url(CONSULTATION_ID),
      body: consultationMock.body,
    });
    mockRoute({
      url: getApiQuestionsV2Url(CONSULTATION_ID),
      body: questionsAllSignedOffMock.body.results.map((question) => ({
        ...question,
        text: question.question_text,
        type: "open",
        status: "confirmed",
      })),
    });
    mockRoute(mockedUpdate);

    render(FinalisingThemesArchive, { consultationId: CONSULTATION_ID });

    await waitFor(() => {
      expect(screen.getAllByText("Signed off").length).toBeGreaterThan(0);
    });
    const user = userEvent.setup();
    await user.click(
      screen.getByRole("button", { name: "Confirm and Proceed to Assignment" }),
    );
    await user.click(
      screen.getByRole("button", { name: "Yes, Start AI Assignment" }),
    );

    await waitFor(() => expect(mockedUpdate.body).toHaveBeenCalled());
  });

  it("should render correct panel for analysis stage", async () => {
    mockRoute({
      ...consultationMock,
      body: {
        ...consultationMock.body,
        stage: "analysis",
      },
    });
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getByText("AI Assignment Complete")).toBeInTheDocument();
    });
  });

  it("should render correct panel for Assignment stage", async () => {
    mockRoute({
      ...consultationMock,
      body: {
        ...consultationMock.body,
        stage: "assigning_themes",
      },
    });
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getByText("AI Assignment in Progress")).toBeInTheDocument();
    });
  });

  it("should render correct panel for finalising themes stage", async () => {
    mockRoute({
      ...consultationMock,
      body: {
        ...consultationMock.body,
        stage: "finalising_themes",
      },
    });
    mockRoute(questionsMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getAllByText("Finalising Themes")).toHaveLength(2);
    });
  });

  it("should render correct panel for finalising themes stage all questions signed off", async () => {
    mockRoute({
      ...consultationMock,
      body: {
        ...consultationMock.body,
        stage: "finalising_themes",
      },
    });
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getByText("All Questions Signed Off")).toBeInTheDocument();
    });
  });

  it("should not render running job alert if there is no running job", async () => {
    mockRoute(consultationMockWithRunningJob(null));
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.queryByText(RUNNING_JOB_ALERT)).not.toBeInTheDocument();
    });
  });

  it("should render running job alert if there is an assign-themes running job", async () => {
    mockRoute(consultationMockWithRunningJob("assign-themes"));
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.getByText(RUNNING_JOB_ALERT)).toBeInTheDocument();
    });
  });

  it("should not render running job alert if there is a find-themes running job", async () => {
    mockRoute(consultationMockWithRunningJob("find-themes"));
    mockRoute(questionsAllSignedOffMock);

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(screen.queryByText(RUNNING_JOB_ALERT)).not.toBeInTheDocument();
    });
  });

  it("should start polling back end if there is an assign-themes running job", async () => {
    const POLL_FREQUENCY = 30;

    mockRoute(consultationMockWithRunningJob("assign-themes"));
    mockRoute(questionsAllSignedOffMock);

    const handleIntervalTickMock = vi.fn();

    render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
      handleIntervalTick: handleIntervalTickMock,
      pollFrequency: POLL_FREQUENCY,
    });

    await waitFor(() => {
      expect(handleIntervalTickMock).toHaveBeenCalled();
    });
  });

  it.each(["find-themes", null])(
    "should not start polling back end if there is not an assign-themes running job",
    async (runningJob) => {
      const POLL_FREQUENCY = 30;

      mockRoute(
        consultationMockWithRunningJob(runningJob as "find-themes" | null),
      );
      mockRoute(questionsAllSignedOffMock);

      const handleIntervalTickMock = vi.fn();

      render(FinalisingThemesArchive, {
        consultationId: CONSULTATION_ID,
        handleIntervalTick: handleIntervalTickMock,
        pollFrequency: POLL_FREQUENCY,
      });

      await waitFor(() => {
        expect(handleIntervalTickMock).not.toHaveBeenCalled();
      });
    },
  );

  it("should match snapshot initially", () => {
    setupMocks();

    const { container } = render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });
    expect(container).toMatchSnapshot();
  });

  it("should match snapshot after loading", async () => {
    setupMocks();

    const { container } = render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });

    await waitFor(() => {
      expect(
        screen.getByText(questionsMock.body.results[0].question_text, {
          exact: false,
        }),
      ).toBeInTheDocument();
    });
    expect(container).toMatchSnapshot();
  });

  it("should match snapshot when a job is running", () => {
    mockRoute(consultationMockWithRunningJob("assign-themes"));
    mockRoute(consultationUpdateMock);
    mockRoute(questionsMock);

    const { container } = render(FinalisingThemesArchive, {
      consultationId: CONSULTATION_ID,
    });
    expect(container).toMatchSnapshot();
  });
});
