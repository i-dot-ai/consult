<script lang="ts">
  import clsx from "clsx";

  import { onMount, onDestroy, type Component, type Snippet } from "svelte";
  import { fade } from "svelte/transition";

  import { OnboardingKeys } from "../../global/types";
  import { cssVars } from "../../global/actions";

  import MaterialIcon from "../MaterialIcon.svelte";
  import Close from "../svg/material/Close.svelte";
  import ChevronRight from "../svg/material/ChevronRight.svelte";
  import Progress from "../Progress/Progress.svelte";
  import Button from "../inputs/Button/Button.svelte";

  interface Step {
    id: string;
    title: string;
    subtitle?: string;
    body: string | Snippet;
    icon?: Component;
    prevButtonText?: string;
    nextButtonText?: string;
  }

  interface TargetRect {
    top: number;
    left: number;
    width: number;
    height: number;
  }

  interface Props {
    key: string;
    steps: Step[];
    overlayPadding?: number;

    // element to trigger update when resized
    // different than window resize event
    resizeObserverTarget?: HTMLElement | null;
  }

  let {
    key = "",
    steps = [],
    overlayPadding = 10,
    resizeObserverTarget,
  }: Props = $props();

  let currStep = $state(0);

  let progressTransition = $state(true);

  let targetRect: TargetRect | null = $state(null);

  const updateTargetRect = () => {
    if (isOnboardingComplete()) {
      return;
    }

    const step = steps[currStep];

    if (!step) {
      return;
    }

    const targetEl = document.getElementById(step.id);
    if (targetEl) {
      const rect = targetEl.getBoundingClientRect();
      targetRect = {
        top: rect.top + window.scrollY - overlayPadding,
        left: rect.left + window.scrollX - overlayPadding,
        width: rect.width + overlayPadding * 2,
        height: rect.height + overlayPadding * 2,
      };
      if (targetEl.scrollIntoView) {
        targetEl.scrollIntoView();
      }
    } else {
      targetRect = null;
    }
  };

  const goNext = () => {
    progressTransition = true;

    if (currStep < steps.length - 1) {
      currStep += 1;
      updateTargetRect();
    } else {
      close();
    }
  };
  const goPrev = () => {
    progressTransition = true;

    if (currStep > 0) {
      currStep -= 1;
      updateTargetRect();
    }
  };

  const close = () => {
    currStep = -1;
    if (key) {
      localStorage.setItem(getStorageKey(), "true");
    }
  };

  const getStorageKey = () => {
    return `${OnboardingKeys.prefix}-${key}`;
  };

  const isOnboardingComplete = () => {
    return localStorage.getItem(getStorageKey());
  };

  onMount(() => {
    updateTargetRect();
    window.addEventListener("resize", updateTargetRect);
    window.addEventListener("scroll", updateTargetRect);

    new ResizeObserver(updateTargetRect).observe(
      resizeObserverTarget || document.body,
    );
  });

  onDestroy(() => {
    window.removeEventListener("resize", updateTargetRect);
    window.removeEventListener("scroll", updateTargetRect);
  });

  const hasMultipleSteps = () => {
    return steps.length > 1;
  };
</script>

{#if targetRect && currStep >= 0 && !isOnboardingComplete()}
  <article transition:fade={{ duration: 300 }} class="absolute left-0 top-0">
    <div
      use:cssVars={{
        "spotlight-top": `${targetRect.top}px`,
        "spotlight-left": `${targetRect.left}px`,
        "spotlight-width": `${targetRect.width}px`,
        "spotlight-height": `${targetRect.height}px`,
      }}
      class={clsx([
        "absolute",
        "top-(--spotlight-top)",
        "left-(--spotlight-left)",
        "w-(--spotlight-width)",
        "h-(--spotlight-height)",
        "p-4",
        "border",
        "border-2",
        "border-primary",
        "rounded-lg",
        "bg-transparent",
        "transition-all",
        "shadow-[0_0px_0px_99999px_rgba(0,0,0,0.8)]",
      ])}
    ></div>

    <div
      use:cssVars={{
        "popover-top": `${targetRect.top + targetRect.height + overlayPadding}px`,
        "popover-left": `${targetRect.left}px`,
      }}
      class={clsx([
        "absolute",
        "top-(--popover-top)",
        "left-(--popover-left)",
        "w-auto",
        "min-w-[80vw]",
        "sm:min-w-[50vw]",
        "md:min-w-[25vw]",
        "p-4",
        "rounded-lg",
        "bg-white",
      ])}
    >
      <header class="mb-8 flex items-start justify-between">
        <div class="flex items-center gap-2">
          {#if steps[currStep].icon}
            <div class="rounded-full bg-primary-light-95 p-1">
              <MaterialIcon color="fill-primary" size="1.2rem">
                {@const Icon = steps[currStep].icon}
                <Icon />
              </MaterialIcon>
            </div>
          {/if}

          <div>
            <h3 class="mb-1 text-sm">
              {steps[currStep].title}
            </h3>
            <p class="text-xs text-surface">
              {steps[currStep].subtitle ||
                `Step ${currStep + 1} of ${steps.length}`}
            </p>
          </div>
        </div>

        <Button variant="ghost" handleClick={close}>
          <MaterialIcon color="fill-surface">
            <Close />
          </MaterialIcon>
        </Button>
      </header>

      <p class="text-xs leading-5 text-surface-dark-25">
        {#if typeof steps[currStep].body === "string"}
          <!-- eslint-disable-next-line svelte/no-at-html-tags -->
          {@html steps[currStep].body}
        {:else}
          {@render (steps[currStep].body as Snippet)()}
        {/if}
      </p>

      <footer>
        {#if hasMultipleSteps()}
          {@const stepWidth = `${Math.round(100 / steps.length)}%`}
          <div
            use:cssVars={{ "step-width": stepWidth }}
            class="flex-no-wrap mt-4 flex gap-1"
          >
            {#each steps as _, i (i)}
              {@const labelText = `Go to step ${i + 1}`}

              <button
                title={labelText}
                aria-label={labelText}
                class={clsx(["w-(--step-width)", "hover:opacity-75"])}
                onclick={() => {
                  // transition only if 1 step difference
                  progressTransition = Math.abs(currStep - i) === 1;

                  currStep = i;
                  updateTargetRect();
                }}
              >
                <Progress
                  value={currStep >= i ? 100 : 0}
                  thickness={1.5}
                  transitionDuration={progressTransition ? 1000 : 0}
                />
              </button>
            {/each}
          </div>
        {/if}

        <div class="mt-4 flex items-center gap-2">
          {#if hasMultipleSteps()}
            <!-- Previous Button -->
            <div class={clsx(["grow", currStep === 0 && "invisible"])}>
              <Button size="xs" handleClick={goPrev} fullWidth={true}>
                <div
                  class={clsx([
                    "flex",
                    "items-center",
                    "gap-1",
                    "px-1",
                    "py-0.5",
                    "w-full",
                  ])}
                >
                  <div class="rotate-180">
                    <MaterialIcon color="black">
                      <ChevronRight />
                    </MaterialIcon>
                  </div>
                  {#if steps[currStep].prevButtonText}
                    {steps[currStep].prevButtonText}
                  {:else}
                    <span class="grow"> Previous </span>
                  {/if}
                </div>
              </Button>
            </div>

            <!-- Skip Button -->
            <div
              class={clsx([
                "my-auto",
                currStep === steps.length - 1 && "invisible",
                "grow",
              ])}
            >
              <Button
                variant="ghost"
                size="xs"
                handleClick={close}
                fullWidth={true}
              >
                <div class="w-full whitespace-nowrap">Skip Tour</div>
              </Button>
            </div>
          {/if}

          <!-- Next Button -->
          <div class="grow">
            <Button
              fullWidth={true}
              variant="primary"
              size="xs"
              handleClick={goNext}
            >
              <div
                class={clsx([
                  "flex",
                  "justify-between",
                  "items-center",
                  "gap-1",
                  "min-w-[10ch]",
                  "px-1",
                  "py-0.5",
                  "w-full",
                ])}
              >
                <div class="flex w-full justify-center text-center">
                  {#if steps[currStep].nextButtonText}
                    {steps[currStep].nextButtonText}
                  {:else}
                    {currStep === steps.length - 1 && "invisible"
                      ? "Finish"
                      : "Next"}
                  {/if}
                </div>
                <div class="shrink-0">
                  <MaterialIcon>
                    <ChevronRight />
                  </MaterialIcon>
                </div>
              </div>
            </Button>
          </div>
        </div>
      </footer>
    </div>
  </article>
{/if}
