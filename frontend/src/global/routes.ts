import urlJoin from "url-join";

import { getDataSetupV2Enabled } from "./utils";

const urlJoinTrailing = (...parts: string[]) => urlJoin(...parts) + "/";

export enum Prefixes {
  ApiV1 = "/api",
  ApiV2 = "/api/v2",
}

export enum Suffixes {
  FinaliseThemes = "finalising-themes",
  Analysis = "analysis",
  Consultations = "consultations",
  Questions = "questions",
  Responses = "responses",
  Respondent = "respondent",
  Respondents = "respondents",
  ToggleFlag = "toggle-flag",
  MarkRead = "mark-read",
  MarkReadBulk = "mark-read-bulk",
  Themes = "themes",
  Users = "users",
  AddUsers = "add-users",
  AssignUsers = "assign-users",
  SelectedThemes = "selected-themes",
  CandidateThemes = "candidate-themes",
  Select = "select",
  ShowNext = "show-next",
  Delete = "delete",
  DataUpload = "data-upload",
  Checks = "checks",
  Finalise = "finalise",
  DeleteQuestions = "delete-questions",
  Answers = "answers",
  Dashboard = "dashboard",
  SelectProvider = "select-provider",
  FileUpload = "upload-file",
  DeepValidation = "deep_validation",
  ApiUpload = "upload",
  ReviewQuestions = "review-questions",
  ChartsAndFilters = "charts-and-filters",
  Demographics = "demographics",
  DemographicOptions = "demographic-options",
  SampleAnswers = "sample-answers",
  Merge = "merge",
}

export enum Routes {
  Home = "/",
  Evaluations = "/evaluations",
  Consultations = "/consultations",
  ConsultationsNew = "/consultations/new",
  Support = "/support",
  HowItWorks = "/guidance",
  DataSharing = "/data-sharing",
  GetInvolved = "/get-involved",
  SignInError = "/sign-in-error",
  Design = "/design",
  SupportDataPipeline = "/support/data-pipeline",
  SupportUsers = "/support/users",
  SupportUsersNew = "/support/users/new",
  SupportConsultations = "/support/consultations",
  SupportEmail = "consult@cabinetoffice.gov.uk",
  SupportQueue = "/django-rq",
  Profile = "/profile",
  Privacy = "/privacy",

  // API Routes
  ApiSignOut = `${Prefixes.ApiV1}/logout/`,
  APIValidateToken = `${Prefixes.ApiV1}/validate-token/`,
  ApiResponses = `${Prefixes.ApiV1}/responses/`,
  ApiConsultations = `${Prefixes.ApiV1}/consultations/`,
  ApiConsultationFolders = `${Prefixes.ApiV1}/consultations/folders/`,
  ApiConsultationSetup = `${Prefixes.ApiV1}/consultations/setup/`,
  ApiConsultationQuestions = `${Prefixes.ApiV1}/questions/`,
  ApiUser = `${Prefixes.ApiV1}/user/`,
  ApiUsers = `${Prefixes.ApiV1}/users/`,
  ApiAstroSignIn = `${Prefixes.ApiV1}/astro/sign-in/`,
  ApiHealth = `${Prefixes.ApiV1}/health/`,

  // External Routes
  ConsultAlertsSlackChannel = "https://i-dot-ai.slack.com/archives/C0930D3DSKW",
  ThemeFinderRepository = "https://github.com/i-dot-ai/themefinder",
}

export const getApiConsultationsRootUrl = () => {
  const prefix = getDataSetupV2Enabled() ? Prefixes.ApiV2 : Prefixes.ApiV1;
  return urlJoinTrailing(prefix, Suffixes.Consultations);
};

export const getApiConsultationV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
  );
};

export const getApiConsultationAssignUsersV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.AssignUsers,
  );
};

export const getApiConsultationUserV2Url = (
  consultationId: string,
  userId: string,
) => {
  const usersUrl = urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Users,
  );
  return `${usersUrl}?user_id=${userId}`;
};

export const getApiQuestionsV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
  );
};

export const getApiQuestionV2Url = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
  );
};

export const getApiQuestionSampleAnswersV2Url = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.SampleAnswers,
  );
};

export const getApiQuestionDemographicsV2Url = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.Demographics,
  );
};

export const getApiQuestionDemographicsMergeV2Url = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.Demographics,
    Suffixes.Merge,
  );
};

export const getApiQuestionResponsesV2Url = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.Responses,
  );
};

export const getApiResponsesV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
  );
};

export const getApiResponseV2Url = (
  consultationId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
    responseId,
  );
};

export const getApiResponseFlagV2Url = (
  consultationId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
    responseId,
    Suffixes.ToggleFlag,
  );
};

export const getApiResponseMarkReadV2Url = (
  consultationId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
    responseId,
    Suffixes.MarkRead,
  );
};

export const getApiResponsesMarkReadBulkV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
    Suffixes.MarkReadBulk,
  );
};

export const getApiResponseThemesV2Url = (
  consultationId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
    responseId,
    Suffixes.Themes,
  );
};

export const getApiShowNextResponseV2Url = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.ShowNext,
  );
};
export const getApiDemographicOptionsV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.Responses,
    Suffixes.DemographicOptions,
  );
};

export const getConsultationViewUrl = (consultationId: string) => {
  return urlJoin(Routes.Consultations, consultationId);
};

export const getConsultationDashboardUrl = (consultationId: string) => {
  return urlJoin(Routes.Consultations, consultationId, Suffixes.Dashboard);
};

export const getConsultationAnalysisUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.Consultations,
    consultationId,
    Suffixes.Analysis,
  );
};

export const getSupportConsultationDeleteUrl = (consultationId: string) => {
  return urlJoin(Routes.SupportConsultations, consultationId, Suffixes.Delete);
};

export const getSupportConsultationImportThemesUrl = (
  consultationId: string,
) => {
  return urlJoin(Routes.SupportConsultations, consultationId, "import-themes");
};

export const getSupportConsultationEvaluationUrl = (consultationId: string) => {
  return urlJoin(Routes.SupportConsultations, consultationId, "evaluation");
};

export const getApiImportFinalisedThemesUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    "import-finalised-themes",
  );
};

export const getFinaliseThemesUrl = (consultationId: string) => {
  return urlJoin(Routes.Consultations, consultationId, Suffixes.FinaliseThemes);
};

export const getFinaliseThemesDetailUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.FinaliseThemes,
    questionId,
  );
};

export const getConsultationEvalUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.Evaluations,
    consultationId,
    Suffixes.Questions,
  );
};

export const getQuestionDetailUrl = (
  consultationId: string,
  questionId: string,
) => {
  if (!consultationId || !questionId) {
    return "#";
  }
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.Questions,
    questionId,
  );
};

export const getRespondentDetailUrl = (
  consultationId: string,
  respondentId: string,
) => {
  if (!consultationId || !respondentId) {
    return "#";
  }
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.Respondent,
    respondentId,
  );
};

export const getApiConsultationUrl = (consultationId: string) => {
  return urlJoinTrailing(Routes.ApiConsultations, consultationId);
};

export const getApiConsultationDeepValidationUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.DeepValidation,
  );
};

export const getApiConsultationUploadUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    Suffixes.ApiUpload,
  );
};

export const getApiConsultationEvaluationUrl = (consultationId: string) => {
  return urlJoinTrailing(Routes.ApiConsultations, consultationId, "evaluation");
};

export const getApiConsultationFoldersUrl = (
  stage: "setup" | "find-themes",
) => {
  const params = new URLSearchParams({ stage });
  return `${Routes.ApiConsultationFolders}?${params.toString()}`;
};

export const getApiFindThemesUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    "find-themes",
  );
};

export const getApiFindThemesV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    "find-themes",
  );
};

export const getApiAssignThemesUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    "assign-themes",
  );
};

export const getApiAssignThemesV2Url = (consultationId: string) => {
  return urlJoinTrailing(
    Prefixes.ApiV2,
    Suffixes.Consultations,
    consultationId,
    "assign-themes",
  );
};

export const getApiAnswersUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
  );
};

export const getApiQuestionThemesUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.Themes,
  );
};

export const getApiDemographicsUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    "demographics",
  );
};

export const getApiQuestionResponsesUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.Responses,
  );
};

export const getApiQuestionsUrl = (
  consultationId: string,
  options?: { include?: string },
) => {
  const base = urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
  );
  if (options?.include) {
    const params = new URLSearchParams({ include: options.include });
    return `${base}?${params.toString()}`;
  }
  return base;
};

export const getApiQuestionUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
  );
};

export const getApiResponseUrl = (consultationId: string, answerId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
    answerId,
  );
};

export const getApiAnswerFlagUrl = (
  consultationId: string,
  answerId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
    answerId,
    Suffixes.ToggleFlag,
  );
};

export const getApiConsultationRespondentsUrl = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Respondents,
  );
};

export const getApiConsultationRespondentUrl = (
  consultationId: string,
  respondentId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Respondents,
    respondentId,
  );
};

export const getQuestionsByRespondentUrl = (
  consultationId: string,
  respondentId: string,
) => {
  return urlJoin(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    `?respondent_id=${respondentId}`,
  );
};

export const getApiGetSelectedThemesUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.SelectedThemes,
  );
};

export const getApiGetSelectedThemeUrl = (
  consultationId: string,
  questionId: string,
  themeId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.SelectedThemes,
    themeId,
  );
};

export const getApiDeleteSelectedThemeUrl = (
  consultationId: string,
  questionId: string,
  themeId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.SelectedThemes,
    themeId,
  );
};

export const getApiUpdateSelectedThemeUrl = (
  consultationId: string,
  questionId: string,
  themeId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.SelectedThemes,
    themeId,
  );
};

export const getApiCreateSelectedThemeUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.SelectedThemes,
  );
};

export const getApiGetGeneratedThemesUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.CandidateThemes,
  );
};

export const getApiSelectGeneratedThemeUrl = (
  consultationId: string,
  questionId: string,
  themeId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.CandidateThemes,
    themeId,
    Suffixes.Select,
  );
};

export const getApiCandidateThemeResponsesUrl = (
  consultationId: string,
  questionId: string,
  themeId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.CandidateThemes,
    themeId,
    Suffixes.Responses,
  );
};

export const getApiConfirmFinalisingThemesUrl = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
  );
};

export const getApiShowNextResponse = (
  consultationId: string,
  questionId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.ShowNext,
  );
};

export const getResponseDetailUrl = (
  consultationId: string,
  questionId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Routes.Evaluations,
    consultationId,
    Suffixes.Questions,
    questionId,
    Suffixes.Responses,
    responseId,
  );
};

export const updateResponseReadStatus = (
  consultationId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
    responseId,
    Suffixes.MarkRead,
  );
};

export const updateResponsesReadStatusBulk = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
    Suffixes.MarkReadBulk,
  );
};

export const getApiQuestionResponse = (
  consultationId: string,
  questionId: string,
  responseId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
    responseId,
  );
};

export const getThemeInformationResponse = (
  consultationId: string,
  questionId: string,
  responseId: string,
) => {
  return urlJoin(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Responses,
    responseId,
    Suffixes.Themes,
  );
};

export const getApiAddUserToConsultation = (consultationId: string) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.AddUsers,
  );
};

export const getApiRemoveUserFromConsultation = (
  consultationId: string,
  userId: string,
) => {
  return urlJoinTrailing(
    Routes.ApiConsultations,
    consultationId,
    Suffixes.Users,
    userId,
  );
};

export const getApiUserDetails = (userId: string) => {
  return urlJoinTrailing(Routes.ApiUsers, userId);
};

export const getSupportConsultationDetails = (consultationId: string) => {
  return urlJoin(Routes.SupportConsultations, consultationId);
};

export const getApiUserConsultations = (userId: string) => {
  return urlJoin(Routes.ApiUsers, userId, "consultations/");
};

export const getSupportUserDetail = (userId: string) => {
  return urlJoin(Routes.SupportUsers, userId);
};

export const getQuestionsUrl = (consultationId: string) => {
  return urlJoin(Suffixes.Consultations, consultationId, Suffixes.Questions);
};

export const getDataUploadUrl = (consultationId: string) => {
  // TODO: Subject to change, update accordingly
  return urlJoin(Routes.Consultations, consultationId, Suffixes.DataUpload);
};

export const getDataUploadChecksUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.Checks,
  );
};

export const getDataUploadFileUploadUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.FileUpload,
  );
};

export const getDataUploadDeleteQuestionsUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.DeleteQuestions,
  );
};

export const getDataUploadDemographicsUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.Demographics,
  );
};

export const getConsultationUsersUrl = (consultationId: string) => {
  return urlJoin(Routes.Consultations, consultationId, Suffixes.Users);
};

export const getConsultationAnswersUrl = (consultationId: string) => {
  // TODO: Subject to change, update accordingly
  return urlJoin(Routes.Consultations, consultationId, Suffixes.Answers);
};

export const getDataUploadSelectProviderUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.SelectProvider,
  );
};

export const getDataUploadReviewQuestionsUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.ReviewQuestions,
  );
};

export const getDataUploadChartsAndFiltersUrl = (consultationId: string) => {
  return urlJoin(
    Routes.Consultations,
    consultationId,
    Suffixes.DataUpload,
    Suffixes.ChartsAndFilters,
  );
};
