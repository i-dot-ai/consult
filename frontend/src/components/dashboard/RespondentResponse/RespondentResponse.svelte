<script lang="ts">
  import clsx from "clsx";

  import { fly } from "svelte/transition";

  import Panel from "../Panel/Panel.svelte";
  import Tag from "../../Tag/Tag.svelte";
  import MaterialIcon from "../../MaterialIcon.svelte";
  import Diamond from "../../svg/material/Diamond.svelte";
  import { getQuestionDetailUrl } from "../../../global/routes";

  export interface Props {
    consultationId: string;
    questionId: string;
    questionTitle: string;
    questionNumber: number;
    responseText: string;
    multiChoice?: string[];
    themes: string[];
    evidenceRich: boolean;
    delay?: number;
  }

  let {
    consultationId = "",
    questionId = "",
    questionTitle = "",
    questionNumber = 0,
    responseText = "",
    multiChoice = [],
    themes = [],
    evidenceRich = false,
    delay = 0,
  }: Props = $props();
</script>

<div transition:fly={{ x: 300, delay: delay }}>
  <Panel border={true} bg={true}>
    <article>
      <header
        class="mb-4 flex flex-col-reverse items-start justify-between gap-2 gap-y-4 md:flex-row"
      >
        <a href={getQuestionDetailUrl(consultationId, questionId)}>
          <div class="flex items-start gap-2">
            <div
              data-testid="question-number"
              class={clsx([
                "question-number",
                "p-1",
                "rounded-lg",
                "border",
                "border-surface-light-80",
                "text-xs",
                "bg-surface-light-95",
                "transition-colors",
              ])}
            >
              Q{questionNumber}
            </div>

            <h3
              class={clsx([
                "text-xs",
                "text-surface",
                "transition-colors",
                "mt-0.5",
              ])}
            >
              {questionTitle}
            </h3>
          </div>
        </a>

        <div class="whitespace-nowrap">
          {#if evidenceRich}
            <Tag variant="warning">
              <MaterialIcon size="0.9rem" color="fill-warning">
                <Diamond />
              </MaterialIcon>

              <span data-testid="evidence-rich-badge" class="text-xs">
                Evidence-rich
              </span>
            </Tag>
          {/if}
        </div>
      </header>

      {#if multiChoice?.length > 0}
        <div>
          <h4 class="mb-1 mt-4 text-xs uppercase text-surface">
            Multiple Choice Response:
          </h4>

          <ul
            class="flex flex-wrap items-center gap-1"
            data-testid="multiple-choice-options"
          >
            {#each multiChoice as multiChoiceAnswer, i (i)}
              <li class="text-xs">
                {multiChoiceAnswer}
              </li>
            {/each}
          </ul>
        </div>
      {/if}

      {#if responseText && responseText.trim().length > 0}
        <div>
          {#if multiChoice?.length > 0}
            <h4 class="mb-1 mt-4 text-xs uppercase text-surface">
              Additional Comments:
            </h4>
          {/if}
          <p class="text-sm" data-testid="response-text">
            {responseText}
          </p>
        </div>
      {/if}

      {#if themes?.length > 0}
        <footer class="mt-4 flex flex-wrap items-center gap-2">
          <small class="text-xs text-surface"> Themes: </small>

          {#each themes as theme (theme)}
            <Tag variant="dark">
              {theme}
            </Tag>
          {/each}
        </footer>
      {/if}
    </article>
  </Panel>
</div>

<style>
  a:hover h3 {
    color: var(--color-primary);
  }
  a:hover .question-number {
    color: white;
    background-color: var(--color-primary);
  }
</style>
