import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from textwrap import shorten
from typing import ClassVar
from uuid import UUID

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.core.validators import BaseValidator
from django.db import models
from django.db.models import Count, Q, QuerySet
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from pgvector.django import VectorField
from simple_history.models import HistoricalRecords

from authentication.models import User

# Both the consultation's S3 folder name and the slug used by the ThemeFinder
# pipeline; assign_consultation_code in data_pipeline derives its truncation
# length from this, so keep it as the single source.
CONSULTATION_CODE_MAX_LENGTH = 256


# TODO: we don't use this anymore, remove it without manage.py makemigrations complaining
class MultipleChoiceSchemaValidator(BaseValidator):
    def compare(self, value, _limit_value):
        pass


class UUIDPrimaryKeyModel(models.Model):
    class Meta:
        abstract = True

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(editable=False, auto_now_add=True)
    modified_at = models.DateTimeField(editable=False, auto_now=True)

    class Meta:
        abstract = True
        ordering: ClassVar[list] = ["created_at"]


class Consultation(UUIDPrimaryKeyModel, TimeStampedModel):  # type:ignore
    class Stage(models.TextChoices):
        SETUP = "setup", "Data Setup"
        FINDING_THEMES = "finding_themes", "Finding Themes"
        FINALISING_THEMES = "finalising_themes", "Finalising Themes"
        ASSIGNING_THEMES = "assigning_themes", "Assigning Themes"
        ANALYSIS = "analysis", "Analysis"

    class ModelName(models.TextChoices):
        GPT_4O = "gpt-4o-sweden"
        GPT_41 = "gpt-4.1"
        CLAUDE_SONNET_55 = "bedrock-claude-sonnet-5-5-eu"

    DEFAULT_MODEL_NAME: ClassVar[str] = ModelName.CLAUDE_SONNET_55
    TASK_MODEL_REQUEST_KWARGS: ClassVar[dict[str, dict[str, object]]] = {
        ModelName.GPT_4O: {"temperature": 0},
        ModelName.GPT_41: {"temperature": 0},
    }

    @property
    def resolved_model_name(self) -> str:
        """Return the configured model, falling back to the application default."""
        return self.model_name or self.DEFAULT_MODEL_NAME

    def task_model_request_kwargs(self, model_name: str | None = None) -> dict[str, object]:
        """Return supported sampling parameters for a task model."""
        return dict(
            self.TASK_MODEL_REQUEST_KWARGS.get(model_name or self.resolved_model_name, {})
        )

    class RunningJob(models.TextChoices):
        FIND_THEMES = "find-themes"
        ASSIGN_THEMES = "assign-themes"
        DELETE_CONSULTATION = "delete-consultation"

    class DataSource(models.TextChoices):
        QUALTRICS = "qualtrics", "Qualtrics"
        CITIZEN_SPACE = "citizen-space", "Citizen Space"

    class SurveyImportStatus(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        VIEWED_OVERVIEW = "viewed_overview", "Viewed overview"
        VIEWED_PROVIDER = "viewed_provider", "Viewed provider"
        VIEWED_CHECKLIST = "viewed_checklist", "Viewed checklist"
        VIEWED_UPLOAD = "viewed_upload", "Viewed upload"
        FILE_UPLOADING = "file_uploading", "File uploading"
        PENDING_QUESTIONS = "pending_questions", "Pending questions"
        PENDING_DEMOGRAPHICS = "pending_demographics", "Pending demographics"
        IMPORT_COMPLETE = "import_complete", "Import complete"
        IMPORT_FAILED = "import_failed", "Import failed"

    title = models.CharField(max_length=256)
    started_at = models.DateTimeField(
        null=True, blank=True, help_text="When the consultation opened to responses."
    )
    closed_at = models.DateTimeField(
        null=True, blank=True, help_text="When the consultation closed to responses."
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_consultations",
        help_text="The user who created this consultation (owner).",
    )
    users = models.ManyToManyField(User)
    stage = models.CharField(
        max_length=32,
        choices=Stage.choices,
        default=Stage.SETUP,
    )
    running_job = models.CharField(
        max_length=32,
        choices=RunningJob,
        null=True,
        default=None,
    )
    data_source = models.CharField(
        max_length=128,
        choices=DataSource,
        null=True,
        default=None,
    )
    survey_import_status = models.CharField(
        max_length=32,
        choices=SurveyImportStatus,
        default=SurveyImportStatus.NOT_STARTED,
    )
    is_v1 = models.BooleanField(
        default=True,
        help_text="whether this consultation's data was created by the legacy V1 pipeline setup "
        "rather than the V2 survey import flow",
    )
    migrated_at = models.DateTimeField(
        null=True,
        blank=True,
        default=None,
        help_text="when this consultation was migrated from the V1 schema to the V2 schema",
    )
    code = models.SlugField(max_length=CONSULTATION_CODE_MAX_LENGTH)
    timestamp = models.SlugField(max_length=256, null=True, blank=True)
    display_ai_selected_themes = models.BooleanField(
        null=True,
        blank=True,
        default=True,
        help_text="does a user see the AI selected themes in the evaluations page?",
    )
    model_name = models.CharField(
        choices=ModelName,
        default=DEFAULT_MODEL_NAME,
        null=True,
        blank=True,
        help_text="llm to use",
    )

    pre_validated_file_upload = models.BooleanField(
        default=False,
        help_text=(
            "Temporary operational flag: when enabled, the V2 deep validation endpoint will "
            "skip expensive file checks and return a successful validation response."
        ),
    )

    def __str__(self):
        return self.title


@dataclass
class SampleResult:
    kept: int
    deleted: int


class Question(UUIDPrimaryKeyModel, TimeStampedModel):
    """
    Combined question model - can have free text, multiple choice, or both.
    Replaces the Question/QuestionPart split.
    """

    # New properties
    class QuestionType(models.TextChoices):
        DEMOGRAPHIC = "demographic", "Demographic"
        CLOSED = "closed", "Closed"
        OPEN = "open", "Open"

    class DashboardRole(models.TextChoices):
        FILTER = "filter", "Filter across all questions"
        STANDALONE = "standalone", "Show on its own"

    closed_question = models.ForeignKey("self", on_delete=models.SET_NULL, blank=True, null=True)
    short_name = models.CharField(max_length=40, blank=True, default="")
    # How a closed question appears on the dashboard; demographic questions always filter.
    dashboard_role = models.CharField(
        max_length=16, choices=DashboardRole.choices, default=DashboardRole.FILTER
    )
    order = models.PositiveSmallIntegerField(blank=True, null=True)
    identifier = models.CharField(blank=True, null=True, max_length=8)
    type = models.CharField(
        max_length=32,
        choices=QuestionType.choices,
        blank=True,
        null=True,
    )

    class ThemeStatus(models.TextChoices):
        DRAFT = "draft", "Draft"
        CONFIGURED = "configured", "Configured"
        FINALISING_THEMES = "finalising_themes", "Finalising Themes"
        CONFIRMED = "confirmed", "Confirmed"

    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE)
    text = models.TextField()
    number = models.IntegerField()
    theme_status = models.CharField(
        max_length=32, choices=ThemeStatus.choices, default=ThemeStatus.DRAFT
    )
    status = models.CharField(max_length=32, choices=ThemeStatus.choices, default=ThemeStatus.DRAFT)

    # Question configuration
    has_free_text = models.BooleanField(default=True)
    has_multiple_choice = models.BooleanField(default=False)
    total_response_count = models.IntegerField(
        default=0,
        help_text="Number of respondents who answered this question (either part for hybrid questions)",
    )
    free_text_response_count = models.IntegerField(
        default=0,
        help_text="Number of responses where free text was submitted",
    )
    multi_choice_response_count = models.IntegerField(
        default=0,
        help_text="Number of respondents that selected at least one multi-choice option",
    )

    @property
    def is_chartable(self) -> bool:
        return self.type in (self.QuestionType.CLOSED, self.QuestionType.DEMOGRAPHIC)

    @property
    def answers_question_id(self) -> UUID | None:
        """The question whose Response rows hold the selectable answers: a closed or
        demographic question holds its own, an open question defers to its closed sibling."""
        if self.is_chartable:
            return self.id
        if self.type == self.QuestionType.OPEN:
            return self.closed_question_id
        return None

    @property
    def answers_question(self) -> "Question | None":
        """Reads the closed_question FK for an open question, so callers looping over
        questions want select_related("closed_question"); answers_question_id is free."""
        answers_question_id = self.answers_question_id
        if answers_question_id is None:
            return None
        return self if answers_question_id == self.id else self.closed_question

    def answer_rows(self, respondent_ids: Iterable[UUID] | None = None) -> "QuerySet[Response]":
        """Blank answers are excluded."""
        answers_question_id = self.answers_question_id
        if answers_question_id is None:
            return Response.objects.none()
        rows = Response.objects.filter(question_id=answers_question_id).exclude(
            Q(text__isnull=True) | Q(text="")
        )
        if respondent_ids is not None:
            rows = rows.filter(respondent_id__in=respondent_ids)
        return rows

    @property
    def proportion_of_audited_answers(self) -> float:
        """Calculate proportion of human-reviewed responses for free text questions"""
        if not self.has_free_text:
            return 0

        if not self.free_text_response_count:
            return 0

        reviewed_responses = self.response_set.filter(
            free_text__isnull=False, annotation__human_reviewed=True
        ).count()

        return reviewed_responses / self.free_text_response_count

    def calculate_response_counts(self, responses=None):
        """Calculate response counts from a queryset. Defaults to all responses for this question."""
        # total_response_count should always represent the total answers to this
        # question, regardless of dashboard filters. When a filtered queryset is
        # passed, we still want total_response_count to remain the unfiltered
        # denormalised total.
        if responses is not None:
            unfiltered_respondents = self.response_set.values("respondent_id").distinct()
            if self.answers_question_id not in (None, self.id):
                # Either part of a hybrid counts as answering it
                unfiltered_respondents = unfiltered_respondents.union(
                    self.answer_rows().values("respondent_id").distinct()
                )
            self.total_response_count = unfiltered_respondents.count()
            if self.has_multiple_choice and not self.has_free_text:
                self.total_response_count = self.answer_rows().values("respondent_id").distinct().count()

        filtered_respondent_ids = None if responses is None else responses.values("respondent_id")
        if responses is None:
            responses = self.response_set.all()

        if self.has_free_text:
            # Prefer canonical v2 text if present, otherwise fall back for legacy/test data.
            has_any_text_value = responses.exclude(text__isnull=True).exists()
            if has_any_text_value:
                self.free_text_response_count = (
                    responses.exclude(text__isnull=True).exclude(text="").count()
                )
            else:
                self.free_text_response_count = (
                    responses.exclude(free_text__isnull=True).exclude(free_text="").count()
                )
        else:
            self.free_text_response_count = 0

        # A respondent who answered only the closed part of a hybrid has no row on
        # the open question, so the unfiltered count reads the answer rows directly.
        self.multi_choice_response_count = (
            self.answer_rows(filtered_respondent_ids).values("respondent_id").distinct().count()
        )

        # total_response_count is the overall response count for the question.
        # If we were passed a filtered queryset, total_response_count was set to
        # the unfiltered total above and should not be overwritten.
        if filtered_respondent_ids is None:
            # For free-text questions this is the raw respondent row count; for multi-choice-only
            # questions we use the number of responses with at least one selected option.
            respondents = responses.values("respondent_id").distinct()
            if self.answers_question_id not in (None, self.id):
                # Either part of a hybrid counts as answering it
                respondents = respondents.union(
                    self.answer_rows().values("respondent_id").distinct()
                )
            self.total_response_count = respondents.count()

            if self.has_multiple_choice and not self.has_free_text:
                self.total_response_count = self.multi_choice_response_count

    def update_response_counts(self):
        """Calculate and persist denormalised response counts."""
        self.calculate_response_counts()
        self.save(
            update_fields=[
                "total_response_count",
                "free_text_response_count",
                "multi_choice_response_count",
            ]
        )

    def get_non_empty_responses(self):
        """
        Get queryset of non-empty responses for this question.
        """
        return self.response_set.filter(
            (Q(text__isnull=False) & ~Q(text=""))
            | (Q(text__isnull=True) & Q(free_text__isnull=False) & ~Q(free_text=""))
        )

    def sample_responses(self, keep_count: int) -> SampleResult:
        """
        Keep a specified number of randomly sampled non-empty responses.
        Delete all other responses including empty responses.
        """
        non_empty = self.get_non_empty_responses()
        current_count = non_empty.count()

        if keep_count < 1:
            raise ValueError("Number of responses to keep must be at least 1")

        if keep_count > current_count:
            raise ValueError(
                f"Number of responses to keep ({keep_count}) cannot exceed current number of responses ({current_count})"
            )

        ids_to_keep = non_empty.order_by("?").values_list("id", flat=True)[:keep_count]
        delete_count, _ = (
            Response.objects.filter(question=self).exclude(id__in=list(ids_to_keep)).delete()
        )

        self.update_response_counts()

        return SampleResult(kept=keep_count, deleted=delete_count)

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=["consultation", "number"], name="unique_question_number"
            ),
        ]
        ordering: ClassVar[list] = ["number"]
        indexes: ClassVar[list] = [
            models.Index(fields=["consultation", "has_free_text"]),
        ]

    def __str__(self):
        return shorten(self.text, width=64, placeholder="...")


class Respondent(UUIDPrimaryKeyModel, TimeStampedModel):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, editable=False)
    themefinder_id = models.IntegerField(null=True, blank=True, editable=False)
    demographics = models.ManyToManyField("DemographicOption", blank=True)
    name = models.TextField(null=True, blank=True)

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        indexes: ClassVar[list] = [
            models.Index(fields=["consultation", "themefinder_id"]),
        ]

    @property
    def identifier(self):
        return self.themefinder_id if self.themefinder_id else self.id


class Response(UUIDPrimaryKeyModel, TimeStampedModel):
    """Response to a question - can include both free text and multiple choice"""

    # New properties
    text = models.TextField(null=True, blank=True)

    respondent = models.ForeignKey(Respondent, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)

    # Response content
    free_text = models.TextField(null=True, blank=True)  # Free text response
    embedding = VectorField(dimensions=settings.EMBEDDING_DIMENSION, null=True, blank=True)
    search_vector = SearchVectorField(null=True, blank=True)
    read_by = models.ManyToManyField(User, through="ResponseReadBy", blank=True)

    class Meta:
        indexes: ClassVar[list] = [
            GinIndex(fields=["search_vector"]),
            models.Index(fields=["question", "id"]),
        ]

    def __str__(self):
        text = self.free_text or self.text
        if text:
            return shorten(text, width=64, placeholder="...")
        return "response"

    def mark_as_read_by(self, user):
        """Mark this response as read by the given user"""
        ResponseReadBy.objects.get_or_create(response=self, user=user)

    def is_read_by(self, user):
        """Check if this response has been read by the given user"""
        return self.read_by.filter(id=user.id).exists()

    def get_readers(self):
        """Get all users who have read this response"""
        return self.read_by.all()


class ResponseReadBy(models.Model):
    response = models.ForeignKey(Response, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together: ClassVar[list] = [("response", "user")]


@receiver(post_save, sender=Response)
def update_search_vector(sender, instance, created, **kwargs):
    # Avoid infinite recursion
    if "search_vector" in (kwargs.get("update_fields") or []):
        return

    # Update the search vector
    Response.objects.filter(pk=instance.pk).update(
        search_vector=SearchVector("text", config="english")
    )


class DemographicOption(UUIDPrimaryKeyModel, TimeStampedModel):
    """Normalized storage of demographic field options for efficient querying across pages"""

    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE)
    field_name = models.CharField(max_length=128)
    field_value = models.JSONField()
    response_count = models.IntegerField(default=0)

    @classmethod
    def update_response_counts(cls, consultation):
        """Update response_count for all options belonging to a consultation."""
        options = list(
            cls.objects.filter(consultation=consultation).annotate(_count=Count("respondent"))
        )
        for option in options:
            option.response_count = option._count
        cls.objects.bulk_update(options, ["response_count"], batch_size=1000)

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=["consultation", "field_name", "field_value"],
                name="unique_demographic_option",
            ),
        ]
        indexes: ClassVar[list] = [
            models.Index(fields=["consultation", "field_name"]),
        ]

    def __str__(self):
        return f"{self.field_name}={self.field_value}"


class SelectedTheme(UUIDPrimaryKeyModel, TimeStampedModel):
    """Themes that have been selected during / after finalising themes"""

    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    name = models.TextField()
    description = models.TextField()
    key = models.CharField(max_length=128, null=True, blank=True)
    version = models.IntegerField(default=1)
    last_modified_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=["question", "key"],
                name="unique_theme",
                condition=models.Q(key__isnull=False),
            ),
        ]
        indexes: ClassVar[list] = [
            models.Index(fields=["question"]),
        ]

    def __str__(self):
        return self.name


@receiver(post_delete, sender=SelectedTheme)
def mark_question_modified_after_selected_theme_delete(sender, instance, **kwargs):
    """Invalidate persisted assignment checkpoints when a selected theme is removed."""
    Question.objects.filter(pk=instance.question_id).update(modified_at=timezone.now())


class CandidateTheme(UUIDPrimaryKeyModel, TimeStampedModel):
    """AI-generated (candidate) themes for a question"""

    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    name = models.TextField()
    description = models.TextField()
    approximate_frequency = models.IntegerField(null=True, blank=True)
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True)
    selectedtheme = models.OneToOneField(
        SelectedTheme, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        indexes: ClassVar[list] = [
            models.Index(fields=["question"]),
        ]

    def __str__(self):
        return self.name


class CandidateThemeResponse(UUIDPrimaryKeyModel, TimeStampedModel):
    """Responses assigned to candidate themes.

    Populated by the assign-themes batch job when run before assigning themes phase,
    so users can see which responses each candidate theme covers when finalising themes.
    """

    candidate_theme = models.ForeignKey(CandidateTheme, on_delete=models.CASCADE)
    response = models.ForeignKey(Response, on_delete=models.CASCADE)

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=["candidate_theme", "response"],
                name="unique_candidate_theme_response",
            ),
        ]
        indexes: ClassVar[list] = [
            models.Index(fields=["candidate_theme"]),
        ]

    def __str__(self):
        return f"{self.candidate_theme.name} -> {self.response_id}"


class ResponseAnnotationTheme(UUIDPrimaryKeyModel, TimeStampedModel):
    """Through model to track original AI vs human-reviewed theme assignments"""

    response_annotation = models.ForeignKey("ResponseAnnotation", on_delete=models.CASCADE)
    theme = models.ForeignKey(SelectedTheme, on_delete=models.CASCADE)
    assigned_by = models.ForeignKey(
        User, on_delete=models.CASCADE, null=True, blank=True
    )  # None for AI, User for human

    history = HistoricalRecords()

    def is_original_ai_assignment(self) -> bool:
        return self.assigned_by is None

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        constraints: ClassVar[list] = [
            models.UniqueConstraint(
                fields=[
                    "response_annotation",
                    "theme",
                ],
                name="unique_theme_assignment",
            ),
        ]


class ResponseAnnotation(UUIDPrimaryKeyModel, TimeStampedModel):
    """AI outputs and human reviews for a response"""

    class Sentiment(models.TextChoices):
        AGREEMENT = "AGREEMENT", "Agreement"
        DISAGREEMENT = "DISAGREEMENT", "Disagreement"
        UNCLEAR = "UNCLEAR", "Unclear"

    response = models.OneToOneField(Response, on_delete=models.CASCADE, related_name="annotation")

    # AI-generated outputs (only for free text responses)
    themes = models.ManyToManyField(SelectedTheme, through=ResponseAnnotationTheme, blank=True)
    sentiment = models.CharField(max_length=12, choices=Sentiment.choices, null=True, blank=True)
    evidence_rich = models.BooleanField(default=False, null=True, blank=True)

    # Human review tracking
    human_reviewed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    flagged_by = models.ManyToManyField(to=User, blank=True, related_name="flagged_by")

    # History tracking
    history = HistoricalRecords()

    @property
    def is_edited(self) -> bool:
        """has this annotation ever been changed?"""
        if self.history.count() > 1:
            return True

        # have associated themes ever been changed by a human?
        return ResponseAnnotationTheme.history.filter(
            response_annotation=self,
            assigned_by__isnull=False,
        ).exists()

    class Meta(UUIDPrimaryKeyModel.Meta, TimeStampedModel.Meta):
        indexes: ClassVar[list] = [
            models.Index(fields=["human_reviewed"]),
            models.Index(fields=["sentiment"]),
            models.Index(fields=["evidence_rich"]),
        ]

    def mark_human_reviewed(self, user):
        """Helper method to mark as human reviewed"""
        self.human_reviewed = True
        self.reviewed_by = user
        self.reviewed_at = timezone.now()
        self.save()

    def add_original_ai_themes(self, themes):
        """Add themes as original AI assignments"""
        for theme in themes:
            ResponseAnnotationTheme.objects.get_or_create(
                response_annotation=self,
                theme=theme,
                defaults={"assigned_by": None},
            )

    def set_human_reviewed_themes(self, themes, user):
        """Set themes as human-reviewed, will override original AI assignments"""
        # Remove existing user-assigned theme assignments

        current_theme_ids = {x.theme_id for x in self.responseannotationtheme_set.all()}
        proposed_theme_ids = {x.id for x in themes}

        self.responseannotationtheme_set.filter(
            theme_id__in=current_theme_ids - proposed_theme_ids
        ).delete()

        for theme_id in proposed_theme_ids - current_theme_ids:
            ResponseAnnotationTheme.objects.create(
                response_annotation=self,
                theme_id=theme_id,
                assigned_by=user,
            )

    def get_original_ai_theme_ids(self):
        """Get IDs of themes originally assigned by AI.

        Combines themes still present with assigned_by=NULL and those
        deleted (found in history) with assigned_by=NULL. This works
        even when bulk_create was used without history signals.
        """
        surviving = set(
            self.responseannotationtheme_set.filter(
                assigned_by__isnull=True,
            ).values_list("theme_id", flat=True)
        )
        deleted = set(
            ResponseAnnotationTheme.history.filter(
                response_annotation=self,
                history_type="-",
                assigned_by__isnull=True,
            ).values_list("theme_id", flat=True)
        )
        return surviving | deleted

    def get_current_theme_ids(self):
        """Get IDs of latest themes assigned by any human or AI"""
        return set(self.themes.values_list("id", flat=True))

    def save(self, *args, **kwargs) -> None:
        """
        Override save to prevent accidental direct theme manipulation.
        Themes should be added using add_original_ai_themes() or set_human_reviewed_themes().
        """
        # Check if themes are being passed via save (which shouldn't happen)
        if "themes" in kwargs:
            raise ValueError(
                "Direct theme assignment through save() is not allowed. "
                "Use add_original_ai_themes() or set_human_reviewed_themes() instead."
            )

        super().save(*args, **kwargs)


class FileUpload(UUIDPrimaryKeyModel, TimeStampedModel):  # type: ignore[misc]
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, editable=False)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    s3_key = models.TextField(null=False, blank=False)
    status = models.CharField(max_length=32, choices=Status, default=Status.PENDING)
    error_message = models.TextField(blank=True, default="")
