<script lang="ts">
  import clsx from "clsx";

  import { onMount } from "svelte";
  import { fade, slide } from "svelte/transition";

  import { createFetchStore } from "../../../global/stores";
  import {
    getApiGetSelectedThemesUrl,
    getApiQuestionUrl,
    getApiQuestionV2Url,
    getFinaliseThemesUrl,
    Routes,
  } from "../../../global/routes";
  import type { Question, SelectedThemesResponse } from "../../../global/types";
  import type { QuestionDetailV2 } from "../../../global/queries/questions/types";

  import Panel from "../../dashboard/Panel/Panel.svelte";
  import TitleRow from "../../dashboard/TitleRow.svelte";
  import Tag from "../../Tag/Tag.svelte";
  import Button from "../../inputs/Button/Button.svelte";
  import MaterialIcon from "../../MaterialIcon.svelte";
  import Price from "../../svg/material/Price.svelte";
  import CheckCircle from "../../svg/material/CheckCircle.svelte";
  import Headphones from "../../svg/material/Headphones.svelte";
  import Help from "../../svg/material/Help.svelte";
  import ArrowForward from "../../svg/material/ArrowForward.svelte";
  import Alert from "../../Alert/Alert.svelte";

  interface Props {
    questionId: string;
    consultationId: string;
    isV2?: boolean;
  }

  let { questionId = "", consultationId = "", isV2 = false }: Props = $props();

  const selectedThemesStore = createFetchStore<SelectedThemesResponse>();
  const questionStore = createFetchStore<Question | QuestionDetailV2>();
  let dataRequested: boolean = $state(false);

  let questionText = $derived(
    $questionStore.data
      ? "text" in $questionStore.data
        ? $questionStore.data.text
        : $questionStore.data.question_text
      : "",
  );

  const questionUrl = isV2
    ? getApiQuestionV2Url(consultationId, questionId)
    : getApiQuestionUrl(consultationId, questionId);

  onMount(() => {
    $selectedThemesStore.fetch(
      getApiGetSelectedThemesUrl(consultationId, questionId),
    );
    $questionStore.fetch(questionUrl);
    dataRequested = true;
  });
</script>

{#snippet selectedThemeCard(name: string, isSkeleton?: boolean)}
  <Panel bg={true}>
    <div
      in:slide
      class={clsx([
        "flex",
        "justify-between",
        "relative",
        "pl-4",
        "text-sm",
        !isSkeleton &&
          clsx([
            "before:absolute",
            "before:top-[45%]",
            "before:left-0",
            "before:transform",
            "before:-translate-y-1/2",
            "before:w-2",
            "before:h-2",
            "before:bg-primary",
            "before:rounded-full",
          ]),
      ])}
    >
      {#if isSkeleton}
        <p
          class="blink w-full select-none bg-surface-light-80 text-xs text-surface-light-95"
        >
          {name}
        </p>
      {:else}
        <h3>{name}</h3>

        <Tag variant="success">Signed Off</Tag>
      {/if}
    </div>
  </Panel>
{/snippet}

<svelte:boundary>
  <section class="my-6">
    <Button
      testId="back-button"
      variant="ghost"
      size="sm"
      handleClick={() => (location.href = getFinaliseThemesUrl(consultationId))}
    >
      <div class="flex items-center gap-2 text-surface-dark-25">
        <div class="rotate-180">
          <MaterialIcon color="fill-surface">
            <ArrowForward />
          </MaterialIcon>
        </div>

        Back to questions
      </div>
    </Button>
  </section>

  {#snippet failed(error)}
    <div>
      {console.error(error)}

      <Panel>
        <Alert variant="error">Unexpected top row error</Alert>
      </Panel>
    </div>
  {/snippet}
</svelte:boundary>

<TitleRow
  level={1}
  title="Finalise Themes"
  subtitle="Finalise themes to use for AI to assign responses to"
>
  <Price slot="icon" />
</TitleRow>

<svelte:boundary>
  <section class="mb-8">
    <Panel bg={false} border={true}>
      <div class="flex gap-4">
        <div class="mt-0.5">
          <MaterialIcon color="fill-success" size="1.2rem">
            <Help />
          </MaterialIcon>
        </div>

        <div>
          <h2 class="text-md">
            {#if !dataRequested || $questionStore.isLoading}
              <div
                class="blink select-none bg-surface-light-95 text-surface-light-95"
              >
                SKELETON
              </div>
            {:else if $questionStore.error}
              <div class="mb-4">
                <Alert variant="error">
                  {$questionStore.error}
                </Alert>
              </div>
            {:else}
              <span in:fade>
                {`Q${$questionStore.data?.number}: ${questionText}`}
              </span>
            {/if}
          </h2>

          <div class="mb-4 mt-2" data-testid="themes-finalised-pill">
            <Tag variant="primary-light">
              <MaterialIcon color="fill-primary">
                <CheckCircle />
              </MaterialIcon>
              <span class="py-0.5">Themes finalised </span>
            </Tag>
          </div>
          <p class="text-sm text-surface">
            Themes for this question have been finalised. The selected themes
            are approved and ready for AI to assign to consultation responses.
          </p>
        </div>

        <div>
          <Button
            size="sm"
            title="Click to contact Consult support"
            handleClick={() =>
              (location.href = `mailto:${Routes.SupportEmail}`)}
          >
            <MaterialIcon size="1.2rem" color="fill-primary">
              <Headphones />
            </MaterialIcon>
            <span class="text-primary">{Routes.SupportEmail}</span>
          </Button>
        </div>
      </div>
    </Panel>
  </section>

  {#snippet failed(error)}
    <div>
      {console.error(error)}

      <Panel>
        <Alert variant="error">Unexpected question details error</Alert>
      </Panel>
    </div>
  {/snippet}
</svelte:boundary>

<svelte:boundary>
  <section>
    <Panel bg={false} border={true}>
      <h2 class="text-md">Selected Themes</h2>

      <!-- TODO: Subtitle disabled -->
      <!-- <p class="text-surface text-sm">
        The following themes have been signed off for this question and are
        ready for analysis.
      </p> -->

      <ul>
        {#if !dataRequested || $selectedThemesStore.isLoading}
          {#each "_".repeat(2) as _, i (i)}
            <li>
              {@render selectedThemeCard("SKELETON", true)}
            </li>
          {/each}
        {:else if $selectedThemesStore.error}
          <div class="my-2">
            <Alert variant="error">
              {$selectedThemesStore.error}
            </Alert>
          </div>
        {:else}
          {#each $selectedThemesStore.data?.results as selectedTheme (selectedTheme.id)}
            <li>
              {@render selectedThemeCard(selectedTheme.name)}
            </li>
          {/each}
        {/if}
      </ul>
    </Panel>
  </section>

  {#snippet failed(error)}
    <div>
      {console.error(error)}

      <Panel>
        <Alert variant="error">Unexpected selected themes error</Alert>
      </Panel>
    </div>
  {/snippet}
</svelte:boundary>

<svelte:boundary>
  <section class="mt-8">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex flex-wrap items-center gap-2">
        <!-- TODO: Button disabled -->
        <!-- <Button
          size="sm"
          variant="primary"
          handleClick={() =>
            (location.href = getQuestionDetailUrl(consultationId, questionId))}
        >
          <div class="flex items-center gap-1">
            <MaterialIcon>
              <Finance />
            </MaterialIcon>
            View Analysis Dashboard
          </div>
        </Button> -->

        <Button
          size="sm"
          handleClick={() =>
            (location.href = getFinaliseThemesUrl(consultationId))}
        >
          Select Another Question
        </Button>
      </div>
    </div>
  </section>

  {#snippet failed(error)}
    <div>
      {console.error(error)}

      <Panel>
        <Alert variant="error">Unexpected bottom row error</Alert>
      </Panel>
    </div>
  {/snippet}
</svelte:boundary>

<style>
  .selected-section :global(div[data-testid="panel-component"]) {
    margin: 0;
  }
</style>
