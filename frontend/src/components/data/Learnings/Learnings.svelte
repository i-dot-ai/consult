<script lang="ts">
  import clsx from "clsx";

  import { fly } from "svelte/transition";

  import Button from "../../inputs/Button/Button.svelte";
  import Title from "../../Title.svelte";
  import MaterialIcon from "../../MaterialIcon.svelte";
  import ChevronRight from "../../svg/material/ChevronRight.svelte";
  import Star from "../../svg/material/Star.svelte";
  import Close from "../../svg/material/Close.svelte";

  interface Item {
    text: string;
    author: string;
    organisation: string;
    abbreviation?: string;
    icon?: string;
  }

  interface Props {
    id?: string;
    title?: string;
    items: Item[];
    onClose?: () => void;
    onPersistentClose?: () => void;
  }

  let {
    id = "learnings-component",
    title = "What other departments have found:",
    items = [],
    onClose = () => {},
    onPersistentClose = () => {},
  }: Props = $props();

  let currStep: number = $state(0);
  let currItem = $derived(items.at(currStep));

  const PREV_BUTTON_LABEL = "Previous Learning";
  const NEXT_BUTTON_LABEL = "Next Learning";

  const getStepLabel = (step: number): string => {
    return `Learning ${step + 1}`;
  };
</script>

<div class={clsx(["border", "border-success", "p-4", "rounded-lg"])}>
  <div class={clsx(["flex", "gap-2", "justify-between", "items-center"])}>
    <Title level={3}>
      <span class={clsx(["block", "text-sm", "font-medium", "mt-2", "mb-4"])}>
        {title}
      </span>
    </Title>

    <div class={clsx(["-mt-1"])}>
      <Button
        variant="ghost"
        handleClick={onClose}
        ariaLabel="close-learnings-panel"
      >
        <MaterialIcon color="fill-surface">
          <Close />
        </MaterialIcon>
      </Button>
    </div>
  </div>

  <div
    {id}
    class={clsx(["bg-surface-light-95", "px-4", "pt-6", "pb-8", "rounded-lg"])}
  >
    <div class="flex gap-4">
      {#if items.length === 0}
        <p
          class={clsx([
            "w-full",
            "text-surface-dark-25",
            "text-sm",
            "text-center",
          ])}
        >
          No learnings available
        </p>
      {:else if currItem}
        <div
          class={clsx([
            "flex",
            "items-center",
            "justify-center",
            "flex-col",
            "mb-auto",
            "py-2",
            "px-4",
            "font-bold",
            "text-xs",
            "text-surface-dark-50",
            "bg-white",
            "border-2",
            "border-surface",
          ])}
        >
          {#if currItem.icon}
            <div
              in:fly={{ y: 200, duration: 300 }}
              class={clsx([
                "w-16",
                "min-h-16",
                "flex",
                "items-center",
                "justify-center",
              ])}
            >
              <img
                src={currItem.icon}
                class={clsx(["block", "w-full"])}
                alt={`${currItem.organisation} icon`}
              />
            </div>
          {:else}
            <MaterialIcon color="fill-surface-dark-50" size="1.5rem">
              <Star fill={true} />
            </MaterialIcon>
            {currItem.abbreviation || currItem.organisation.charAt(0)}
          {/if}
        </div>
        <div>
          <p class={clsx(["text-sm", "text-surface-dark-25", "mb-2"])}>
            {`"${currItem.text}"`}
          </p>

          <Title level={4}>
            <span class={clsx(["font-medium", "text-xs"])}>
              {currItem.author}
            </span>
          </Title>
          <p class={clsx(["text-xs", "text-surface-dark-25"])}>
            {currItem.organisation}
          </p>
        </div>
      {/if}
    </div>
  </div>

  <div class={clsx(["grid-cols-3 gap-4 md:grid"])}>
    <!-- To offset items by 1 -->
    <div class="invisible shrink-0"></div>

    <div
      class={clsx([
        "flex",
        "justify-center",
        "items-center",
        "gap-1",
        "flex-wrap",
        "p-2",
        "mt-2",
        "shrink-0",
      ])}
    >
      <div class={clsx(["flex", "my-auto", "rotate-180"])}>
        <Button
          disabled={items.length === 0}
          title={PREV_BUTTON_LABEL}
          ariaLabel={PREV_BUTTON_LABEL}
          ariaControls={id}
          handleClick={() => {
            const intendedStep = currStep - 1;
            if (intendedStep < 0) {
              currStep = items.length - 1;
            } else {
              currStep = intendedStep;
            }
          }}
        >
          <MaterialIcon color="fill-surface">
            <ChevronRight />
          </MaterialIcon>
        </Button>
      </div>

      {#each items as _, i (i)}
        <Button
          variant="dot"
          highlighted={currStep === i}
          highlightVariant="approve"
          handleClick={() => {
            currStep = i;
          }}
          ariaLabel={getStepLabel(i)}
          title={getStepLabel(i)}
          ariaControls={id}
          testId="Learnings Button"
        />
      {/each}

      <div class={clsx(["flex", "my-auto"])}>
        <Button
          disabled={items.length === 0}
          title={NEXT_BUTTON_LABEL}
          ariaLabel={NEXT_BUTTON_LABEL}
          ariaControls={id}
          handleClick={() => {
            const intendedStep = currStep + 1;
            if (intendedStep > items.length - 1) {
              currStep = 0;
            } else {
              currStep = intendedStep;
            }
          }}
        >
          <MaterialIcon color="fill-surface">
            <ChevronRight />
          </MaterialIcon>
        </Button>
      </div>
    </div>

    <div class="m-auto mt-4 flex justify-center md:block">
      <Button handleClick={onPersistentClose} variant="ghost">
        <div class={clsx(["underline", "text-xs", "text-surface"])}>
          Don't show me this again
        </div>
      </Button>
    </div>
  </div>
</div>
