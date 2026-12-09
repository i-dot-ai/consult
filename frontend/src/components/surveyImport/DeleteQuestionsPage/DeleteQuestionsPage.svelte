<script lang="ts">
  import Alert from "../../Alert/Alert.svelte";
  import Button from "../../inputs/Button/Button.svelte";
  import Checkbox from "../../inputs/Checkbox/Checkbox.svelte";
  import Modal from "../../Modal/Modal.svelte";
  import Warning from "../../svg/material/Warning.svelte";

  import { SvelteMap, SvelteSet } from "svelte/reactivity";

  import {
    buildListQuestionsQuery,
    deleteQuestion,
  } from "../../../global/queries/questions";
  import { fetchSampleAnswers } from "../../../global/queries/responses";
  import {
    getDataUploadUrl,
    getDataUploadReviewQuestionsUrl,
    getConsultationViewUrl,
  } from "../../../global/routes";
  import type { Question, SampleAnswers } from "../../../global/types";
  import StepHeader from "../StepHeader/StepHeader.svelte";

  interface Props {
    consultationId: string;
  }

  let { consultationId }: Props = $props();

  const questionsQuery = buildListQuestionsQuery(consultationId);

  let questions: Question[] = $derived(
    questionsQuery.query.data?.results ?? [],
  );

  let selectedIds = new SvelteSet<string>();
  let expandedIds = new SvelteSet<string>();
  let confirmOpen = $state(false);
  let deleting = $state(false);
  let deleteError = $state("");
  let successMessage = $state("");

  let selectedQuestions = $derived(
    questions.filter((q) => selectedIds.has(q.id)),
  );

  let questionIndexMap = $derived(
    new Map(questions.map((q, i) => [q.id, i + 1])),
  );

  const freeTextSamples = new SvelteMap<string, SampleAnswers>();
  const freeTextFailed = new SvelteSet<string>();

  async function fetchFreeTextSample(questionId: string) {
    if (freeTextSamples.has(questionId)) return;
    freeTextFailed.delete(questionId);
    try {
      const sample = await fetchSampleAnswers(consultationId, questionId);
      freeTextSamples.set(questionId, sample);
    } catch {
      freeTextFailed.add(questionId);
    }
  }

  function toggleSelected(id: string, checked: boolean) {
    if (checked) {
      selectedIds.add(id);
    } else {
      selectedIds.delete(id);
    }
  }

  function clearSelection() {
    selectedIds.clear();
  }

  function toggleExpanded(question: Question) {
    if (expandedIds.has(question.id)) {
      expandedIds.delete(question.id);
    } else {
      expandedIds.add(question.id);
      if (question.has_free_text && !question.has_multiple_choice) {
        fetchFreeTextSample(question.id);
      }
    }
  }

  async function handleConfirmDelete() {
    deleting = true;
    deleteError = "";

    try {
      const results = await Promise.allSettled(
        selectedQuestions.map((question) =>
          deleteQuestion(consultationId, question.id),
        ),
      );

      const failed = results.filter((result) => result.status === "rejected");
      const succeeded = results.length - failed.length;

      if (succeeded > 0) {
        successMessage = `${succeeded} ${succeeded === 1 ? "question has" : "questions have"} been deleted.`;
        await questionsQuery.fetch();
      }
      if (failed.length > 0) {
        deleteError = `${failed.length} ${failed.length === 1 ? "question" : "questions"} could not be deleted.`;
      }
    } finally {
      clearSelection();
      confirmOpen = false;
      deleting = false;
    }
  }
</script>

<StepHeader
  title="Delete questions"
  backText="Back to the consultation"
  backUrl={getConsultationViewUrl(consultationId)}
/>

<p class="mt-3.5 mb-[26px] text-[15px] leading-relaxed text-surface">
  Consult reads every column in the file as a question. Delete any that are not
  questions, such as response IDs or dates. If every one is a question,
  continue.
</p>

{#if successMessage}
  <div class="mb-6">
    <Alert variant="success" onTimeout={() => (successMessage = "")}>
      {successMessage}
    </Alert>
  </div>
{/if}

{#if deleteError}
  <div class="mb-6">
    <Alert variant="error" onTimeout={() => (deleteError = "")}>
      {deleteError}
    </Alert>
  </div>
{/if}

<div class="rounded-xl border border-surface-light-50 bg-white">
  <div class="px-7 py-4 text-[15px] text-surface">
    {#if questionsQuery.query.isPending}
      Loading questions...
    {:else if questionsQuery.query.isError}
      Failed to load questions.
    {:else}
      {questions.length}
      {questions.length === 1 ? "question" : "questions"}
    {/if}
  </div>

  {#if selectedIds.size > 0}
    <div
      class="mx-7 mb-4 flex items-center gap-4 rounded-lg border border-surface-light-50 bg-surface-light-95 px-4 py-3"
    >
      <span class="text-[15px] font-medium text-surface-dark-50">
        {selectedIds.size} selected
      </span>
      <Button
        size="sm"
        variant="danger"
        handleClick={() => (confirmOpen = true)}
      >
        Delete selected questions
      </Button>
      <Button size="sm" variant="ghost" handleClick={clearSelection}>
        Clear selection
      </Button>
    </div>
  {/if}

  {#if !questionsQuery.query.isPending && !questionsQuery.query.isError}
    <div class="border-t border-surface-light-80">
      <div
        class="grid grid-cols-[3rem_4rem_1fr] px-7 py-2 text-sm text-surface"
      >
        <span></span>
        <span>No.</span>
        <span>Question</span>
      </div>

      {#each questions as question, i (question.id)}
        <div class="border-t border-surface-light-80">
          <div class="grid grid-cols-[3rem_4rem_1fr] items-start px-7 py-4">
            <div class="pt-0.5">
              <Checkbox
                id={`question-${question.id}`}
                checked={selectedIds.has(question.id)}
                label={question.question_text}
                hideLabel
                onchange={(checked) => toggleSelected(question.id, checked)}
              />
            </div>
            <span class="text-[15px] text-surface">Q{i + 1}</span>
            <div>
              <p class="text-[15px] text-surface-dark-50">
                {question.question_text}
              </p>
              <div class="mt-2">
                <Button
                  variant="text"
                  size="sm"
                  noPadding={true}
                  ariaExpanded={expandedIds.has(question.id)}
                  handleClick={() => toggleExpanded(question)}
                >
                  {expandedIds.has(question.id)
                    ? "Hide answers"
                    : "Show answers"}
                </Button>
              </div>

              {#if expandedIds.has(question.id)}
                {@const sample = freeTextSamples.get(question.id)}
                <div
                  class="mt-3 rounded-lg bg-surface-light-95 p-3 text-sm text-surface"
                >
                  {#if question.has_free_text && !question.has_multiple_choice}
                    {#if freeTextFailed.has(question.id)}
                      No answers for this question.
                    {:else if !sample}
                      Loading answers...
                    {:else if sample.answers.length === 0}
                      No answers for this question.
                    {:else}
                      <p class="mb-1.5 text-xs">
                        A sample. {sample.answers.length} of {sample.total_count}
                        answers to this question
                      </p>
                      {#each sample.answers as text, i (i)}
                        <p
                          class="leading-relaxed text-surface-dark-50 not-last:mb-2"
                        >
                          {text}
                        </p>
                      {/each}
                    {/if}
                  {:else if question.total_response_count === 0}
                    No answers for this question.
                  {:else}
                    {@const sample =
                      question.multiple_choice_answer?.slice(0, 3) ?? []}
                    <p class="mb-1.5 text-xs">
                      A sample. {sample.length} of {question.total_response_count}
                      answers to this question
                    </p>
                    {#each sample as answer (answer.id)}
                      <p
                        class="leading-relaxed text-surface-dark-50 not-last:mb-2"
                      >
                        {answer.text}
                      </p>
                    {/each}
                  {/if}
                </div>
              {/if}
            </div>
          </div>
        </div>
      {/each}
    </div>
  {/if}
</div>

<div class="mt-7 flex flex-wrap justify-between gap-2">
  <Button size="sm" href={getDataUploadUrl(consultationId)}>
    Back to overview
  </Button>
  <Button
    size="sm"
    variant="primary"
    href={getDataUploadReviewQuestionsUrl(consultationId)}
  >
    Continue to review questions
  </Button>
</div>

<Modal
  variant="warning"
  open={confirmOpen}
  setOpen={(open) => {
    if (!open) confirmOpen = false;
  }}
  title="Delete questions"
  Icon={Warning}
  confirmText="Delete questions"
  confirmDisabled={deleting}
  handleConfirm={handleConfirmDelete}
>
  <p class="mb-4 text-[15px] leading-relaxed text-surface">
    Deleting removes the questions and their answers from Consult. This cannot
    be undone.
  </p>
  <div
    class="mb-4 max-h-48 overflow-y-auto rounded-lg border border-surface-light-80 bg-surface-light-95 px-4 py-3"
  >
    {#each selectedQuestions as q (q.id)}
      <p class="py-1.5 text-[15px] text-surface-dark-50">
        <span class="text-surface">Q{questionIndexMap.get(q.id)}</span>
        {q.question_text}
      </p>
    {/each}
  </div>
</Modal>
