import { type Component } from "svelte";

import type { Mock } from "../../global/types";

import ProgressStory from "../Progress/ProgressStory.svelte";
import HeaderStory from "../Header/HeaderStory.svelte";
import FooterStory from "../Footer/FooterStory.svelte";
import AccordionStory from "../Accordion/AccordionStory.svelte";
import PanelStory from "../dashboard/Panel/PanelStory.svelte";
import DemographicGroupStory from "../DemographicGroup/DemographicGroupStory.svelte";
import RespondentSidebarItemStory from "../dashboard/RespondentSidebarItem/RespondentSidebarItemStory.svelte";
import ThemeFormStory from "../finalising-themes/ThemeForm/ThemeFormStory.svelte";
import SelectedThemeCardStory from "../finalising-themes/SelectedThemeCard/SelectedThemeCardStory.svelte";
import ResponsesListStory from "../finalising-themes/ResponsesList/ResponsesListStory.svelte";
import GeneratedThemeCardStory from "../finalising-themes/GeneratedThemeCard/GeneratedThemeCardStory.svelte";
import FinalisingThemesDetailStory from "../screens/FinalisingThemesDetail/FinalisingThemesDetailStory.svelte";
import NavigationHeaderStory from "../navigation/Header/HeaderStory.svelte";
import HeaderConsultStory from "../navigation/HeaderConsult/HeaderConsultStory.svelte";
import BreadcrumbsStory from "../navigation/Breadcrumbs/BreadcrumbsStory.svelte";
import ProfileButtonStory from "../navigation/ProfileButton/ProfileButtonStory.svelte";
import FloatingPanelStory from "../navigation/FloatingPanel/FloatingPanelStory.svelte";
import ChecklistStory from "../data/Checklist/ChecklistStory.svelte";
import IntroCardStory from "../data/IntroCard/IntroCardStory.svelte";
import LearningsStory from "../data/Learnings/LearningsStory.svelte";
import IntroPageStory from "../data/IntroPage/IntroPageStory.svelte";
import StepOneAPageStory from "../data/StepOneAPage/StepOneAPageStory.svelte";
import StepOneBPageStory from "../data/StepOneBPage/StepOneBPageStory.svelte";
import ConsultationListStory from "../screens/ConsultationList/ConsultationListStory.svelte";
import ConsultationDetailStory from "../screens/ConsultationDetail/ConsultationDetailStory.svelte";
import FileVerifiedStory from "../data/FileVerified/FileVerifiedStory.svelte";
import StepsTitleStory from "../data/StepsTitle/StepsTitleStory.svelte";
import FileInputStory from "../inputs/FileInput/FileInputStory.svelte";
import CreateConsultationFormStory from "../screens/CreateConsultationForm/CreateConsultationFormStory.svelte";
import EditUserStory from "../screens/EditUserForm/EditUserStory.svelte";
import ConsultationAnalysisStory from "../screens/ConsultationAnalysis/ConsultationAnalysisStory.svelte";
import FinalisingThemesDetailCompletedStory from "../screens/FinalisingThemesDetailCompleted/FinalisingThemesDetailCompletedStory.svelte";
import AddUserFormStory from "../screens/AddUserForm/AddUserFormStory.svelte";
import RespondentDetailStory from "../screens/RespondentDetail/RespondentDetailStory.svelte";
import DeleteUserStory from "../screens/DeleteUserForm/DeleteUserStory.svelte";
import FindThemesFormStory from "../screens/FindThemesForm/FindThemesFormStory.svelte";
import QuestionDetailStory from "../screens/QuestionDetail/QuestionDetailStory.svelte";
import FinalisingThemesArchiveStory from "../screens/FinalisingThemesArchive/FinalisingThemesArchiveStory.svelte";
import ThemeSelectionFormStory from "../screens/ThemeSelectionForm/ThemeSelectionFormStory.svelte";
import QuestionsReviewListStorySvelte from "../screens/QuestionsReviewList/QuestionsReviewListStory.svelte";
import ManageConsultationsArchiveStory from "../screens/ManageConsultationsArchive/ManageConsultationsArchiveStory.svelte";
import ErrorScreenStory from "../screens/ErrorScreen/ErrorScreenStory.svelte";
import ChartStory from "../Chart/ChartStory.svelte";
import DataTableStory from "../DataTable/DataTableStory.svelte";
import PaginationStory from "../Pagination/PaginationStory.svelte";
import AlertStory from "../Alert/AlertStory.svelte";
import AddConsultationFormStory from "../screens/AddConsultationForm/AddConsultationFormStory.svelte";
import ConsultationViewStory from "../screens/ConsultationView/ConsultationViewStory.svelte";
import StepTitleStory from "../surveyImport/StepTitle/StepTitleStory.svelte";
import OverviewStory from "../screens/surveyImport/Overview/OverviewStory.svelte";
import OutsideConsultTagStory from "../surveyImport/OutsideConsultTag/OutsideConsultTagStory.svelte";
import RadioCardsStory from "../inputs/RadioCards/RadioCardsStory.svelte";
import ExportResponsesPageStory from "../surveyImport/ExportResponsesPage/ExportResponsesPageStory.svelte";
import ChartsAndFiltersPageStory from "../screens/surveyImport/ChartsAndFiltersPage/ChartsAndFiltersPageStory.svelte";
import FileUploadStory from "../screens/surveyImport/FileUpload/FileUploadStory.svelte";
import ChecksPageStory from "../screens/surveyImport/ChecksPage/ChecksPageStory.svelte";
import ReviewQuestionsPageStory from "../surveyImport/ReviewQuestionsPage/ReviewQuestionsPageStory.svelte";
import ConsultationPeopleStory from "../screens/ConsultationPeople/ConsultationPeopleStory.svelte";
import ButtonStory from "../inputs/Button/ButtonStory.svelte.ts";
import StagesSidebarStory from "../StagesSidebar/StagesSidebarStory.svelte.ts";

interface StoryProp {
  name: string;
  value: unknown;
  type: "number" | "text" | "bool" | "select" | "json" | "html" | "func";
  schema?: string;
  rawHtml?: string;
  label?: string;
  options?: {
    label: string;
    value: unknown;
  }[];
}
interface StoryConfig {
  name: string;
  props?: unknown;
  mocks?: Mock[];
}
interface Story {
  name: string;
  component: Component;
  category?: string;
  props: StoryProp[];
  stories: StoryConfig[];
  mocks?: Mock[];
}

export default [
  ProgressStory,
  HeaderStory,
  FooterStory,
  AccordionStory,
  PanelStory,
  DemographicGroupStory,
  RespondentSidebarItemStory,
  ThemeFormStory,
  SelectedThemeCardStory,
  ResponsesListStory,
  GeneratedThemeCardStory,
  FinalisingThemesDetailStory,
  NavigationHeaderStory,
  HeaderConsultStory,
  BreadcrumbsStory,
  ProfileButtonStory,
  FloatingPanelStory,
  ChecklistStory,
  IntroCardStory,
  LearningsStory,
  IntroPageStory,
  StepOneAPageStory,
  StepOneBPageStory,
  ConsultationListStory,
  ConsultationDetailStory,
  FileVerifiedStory,
  StepsTitleStory,
  FileInputStory,
  CreateConsultationFormStory,
  EditUserStory,
  ConsultationAnalysisStory,
  FinalisingThemesDetailCompletedStory,
  AddUserFormStory,
  RespondentDetailStory,
  DeleteUserStory,
  FindThemesFormStory,
  QuestionDetailStory,
  FinalisingThemesArchiveStory,
  ThemeSelectionFormStory,
  QuestionsReviewListStorySvelte,
  ManageConsultationsArchiveStory,
  ErrorScreenStory,
  ChartStory,
  DataTableStory,
  PaginationStory,
  AlertStory,
  AddConsultationFormStory,
  ConsultationViewStory,
  StepTitleStory,
  OverviewStory,
  OutsideConsultTagStory,
  RadioCardsStory,
  ExportResponsesPageStory,
  FileUploadStory,
  ChecksPageStory,
  ReviewQuestionsPageStory,
  ChartsAndFiltersPageStory,
  ConsultationPeopleStory,
  ButtonStory,
  StagesSidebarStory,
] as Story[];
