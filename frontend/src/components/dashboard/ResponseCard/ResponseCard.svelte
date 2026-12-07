<script lang="ts">
  import clsx from "clsx";

  import type { ResponseTheme } from "../../../global/types";
  import { themeFilters } from "../../../global/state.svelte";

  import HighlightedText from "../HighlightedText/HighlightedText.svelte";
  import Button from "../../inputs/Button/Button.svelte";
  import Panel from "../Panel/Panel.svelte";
  import Tag from "../../Tag/Tag.svelte";
  import MaterialIcon from "../../MaterialIcon.svelte";
  import Diamond from "../../svg/material/Diamond.svelte";
  import EditPanel from "../EditPanel/EditPanel.svelte";
  import FlagButton from "../FlagButton/FlagButton.svelte";
  import Person from "../../svg/material/Person.svelte";
  import { getRespondentDetailUrl } from "../../../global/routes";

  export interface Props {
    consultationId?: string;
    questionId?: string;
    answerId?: string;
    respondentDisplayId?: string;
    respondentId?: string;
    text?: string;
    demoData?: string[];
    evidenceRich?: boolean | null;
    multiAnswers?: string[];
    themes?: ResponseTheme[];
    themeOptions?: ResponseTheme[];
    skeleton?: boolean;
    highlightText?: string;
    isFlagged?: boolean;
    isEdited?: boolean;
    resetData?: () => void;
    onInteract?: () => void;
  }

  let {
    consultationId = "",
    questionId = "",
    answerId = "",
    respondentDisplayId = "",
    respondentId = "",
    text = "",
    demoData = [],
    evidenceRich: evidenceRichProp = false,
    multiAnswers = [],
    themes: themesProp = [],
    themeOptions = [],
    skeleton = false,
    highlightText = "",
    isFlagged: isFlaggedProp = false,
    isEdited: isEditedProp = false,
    onInteract = () => {},
  }: Props = $props();

  let isFlagged = $derived(isFlaggedProp);
  let isEdited = $derived(isEditedProp);
  let themes = $derived(themesProp);
  let evidenceRich = $derived(evidenceRichProp);

  let editing: boolean = $state(false);
</script>

<Panel>
  <article
    class={clsx([
      "flex",
      "flex-col",
      "gap-2",
      "w-full",
      "rounded-xl",
      "leading-6",
      "transition-all",
      "duration-300",
      editing && clsx(["outline-solid", "outline-4", "outline-success", "p-2"]),
    ])}
  >
    <header
      class={clsx([
        "flex",
        "justify-between",
        "items-start",
        "gap-1",
        "flex-wrap",
        "text-sm",
        "flex-col-reverse",
        "md:flex-row",
      ])}
    >
      {#if (demoData && demoData.length > 0) || evidenceRich || skeleton}
        <div
          class={clsx([
            "flex",
            "flex-wrap",
            "items-center",
            "gap-2",
            "max-w-[75%]",
          ])}
        >
          {#if skeleton}
            {#each "_".repeat(3) as _, i (i)}
              <div class="blink">
                <Tag>
                  <span
                    class="select-none bg-surface-light-95 text-xs text-surface-light-95"
                  >
                    skeleton
                  </span>
                </Tag>
              </div>
            {/each}
          {:else}
            {#each demoData as demoDataItem, i (i)}
              <Tag>
                <span class="text-xs">{demoDataItem.replaceAll("'", "")}</span>
              </Tag>
            {/each}
          {/if}

          {#if evidenceRich && !skeleton}
            <Tag variant="warning">
              <MaterialIcon size="1rem" color="fill-warning-dark-25">
                <Diamond />
              </MaterialIcon>

              <span class="text-xs">Evidence-rich</span>
            </Tag>
          {/if}

          {#if isEdited && !skeleton}
            <Tag variant="success">
              <span class="text-xs">Edited</span>
            </Tag>
          {/if}
        </div>
      {/if}

      <div class="ml-auto flex items-center gap-2">
        {#if !skeleton}
          <FlagButton
            {consultationId}
            {questionId}
            {answerId}
            resetData={() => {
              isFlagged = !isFlagged;
              onInteract();
            }}
            {isFlagged}
          />

          <EditPanel
            {consultationId}
            {questionId}
            {answerId}
            {themeOptions}
            {evidenceRich}
            {themes}
            resetData={(updatedThemes, updatedEvidenceRich) => {
              themes = updatedThemes;
              evidenceRich = updatedEvidenceRich ?? false;
              isEdited = true;
              onInteract();
            }}
            setEditing={(val: boolean) => (editing = val)}
          />
        {/if}

        <small
          title="Respondent ID"
          class={clsx([
            "whitespace-nowrap",
            skeleton &&
              "blink select-none bg-surface-light-95 text-surface-light-95",
          ])}
        >
          {#if skeleton}
            SKELETON
          {:else}
            <div class="m-auto">
              <Button
                size="xs"
                testId="respondent-button-{respondentDisplayId}"
                handleClick={() => {
                  location.href =
                    getRespondentDetailUrl(consultationId, respondentId) +
                    `?themefinder_id=${respondentDisplayId}&question_id=${questionId}`;
                }}
              >
                <MaterialIcon color="fill-surface" size="0.8rem">
                  <Person />
                </MaterialIcon>

                <span class="ml-1">ID: {respondentDisplayId}</span>
              </Button>
            </div>
          {/if}
        </small>
      </div>
    </header>

    {#if skeleton}
      <p
        class={clsx([
          "bg-surface-light-95",
          "text-surface-light-95",
          "select-none",
          "blink",
        ])}
      >
        {"SKELETON ".repeat(20)}
      </p>
    {:else if text}
      <p>
        <HighlightedText {text} highlight={highlightText} />
      </p>
    {/if}

    {#if multiAnswers && multiAnswers.length > 0 && !skeleton}
      <ul class={clsx(["flex", "gap-2", "flex-wrap", "my-1"])}>
        {#each multiAnswers as multiAnswer, i (i)}
          <Tag>
            <span class="text-xs">{multiAnswer}</span>
          </Tag>
        {/each}
      </ul>
    {/if}

    {#if themes && themes.length > 0 && !skeleton}
      <footer class={clsx(["flex", "items-center", "gap-1", "flex-wrap"])}>
        <small class="text-surface"> Themes: </small>
        {#each themes as theme (theme.id)}
          <Button
            handleClick={() => themeFilters.update(theme.id)}
            highlighted={themeFilters.filters.includes(theme.id)}
            highlightVariant="light"
            size="xs"
          >
            {theme.name}
          </Button>
        {/each}
      </footer>
    {/if}
  </article>
</Panel>
