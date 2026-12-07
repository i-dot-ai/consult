<script lang="ts">
  import clsx from "clsx";

  import {
    getConsultationDashboardUrl,
    getFinaliseThemesUrl,
    Routes,
  } from "../../../global/routes";

  import MaterialIcon from "../../MaterialIcon.svelte";
  import Check from "../../svg/material/Check.svelte";
  import Help from "../../svg/material/Help.svelte";
  import Button from "../../inputs/Button/Button.svelte";

  interface item {
    text: string;
    url: string;
    isAi?: boolean;
  }

  const STAGES = [
    "data_setup",
    "theme_find",
    "finalising_themes",
    "assigning_themes",
    "quality_check",
    "analysis",
  ];

  interface Props {
    consultationId?: string;
    consultationStage?: string;
  }

  let { consultationId = "", consultationStage = "analysis" }: Props = $props();

  let currStage: number = $derived(
    STAGES.findIndex((stage) => stage === consultationStage),
  );

  const items: item[] = $derived([
    {
      text: "Set up data",
      url: Routes.Consultations,
    },
    {
      text: "Find themes (AI)",
      url: `${Routes.HowItWorks}#find-themes`,
      isAi: true,
    },
    {
      text: "Finalise themes",
      url: getFinaliseThemesUrl(consultationId),
    },
    {
      text: "Assign themes (AI)",
      url: `${Routes.HowItWorks}#assign-themes`,
      isAi: true,
    },
    {
      text: "Check quality",
      url: `${Routes.HowItWorks}#check-quality`,
    },
    {
      text: "Analyse",
      url: getConsultationDashboardUrl(consultationId),
    },
  ]);
</script>

<nav
  aria-label="breadcrumbs"
  class={clsx([
    "flex",
    "flex-col-reverse",
    "items-center",
    "justify-center",
    "gap-0",
    "lg:flex-row",
    "lg:gap-4",
  ])}
>
  <ol
    class={clsx([
      "flex",
      "w-full",
      "items-center",
      "justify-between",
      "gap-2",
      "overflow-x-auto",
      "lg:w-auto",
    ])}
  >
    {#each items as item, i (i)}
      <li class="" aria-current={i === currStage ? "page" : undefined}>
        <a
          href={item.url}
          class="block p-4 hover:bg-surface-light-95 focus-highlighted-outline"
        >
          <div class="flex flex-col items-center justify-start gap-4">
            <div
              data-testid={i > currStage
                ? "future-stage"
                : i < currStage
                  ? "past-stage"
                  : "current-stage"}
              class={clsx([
                "flex h-8 w-8 items-center justify-center rounded-full ring-3",
                // future stages
                i > currStage && "bg-surface-light-50 ring-surface-light-80",
                // past stages
                i < currStage && "bg-success ring-success-light-80",
                // current stage
                i === currStage &&
                  "animate-pulse bg-primary ring-primary-light-80",
              ])}
            >
              {#if i < currStage}
                <MaterialIcon size="1.5rem">
                  <Check />
                </MaterialIcon>
              {:else if item.isAi}
                <span class="text-white">AI</span>
              {/if}
            </div>
            <span
              class={clsx([
                "min-h-12",
                "text-center",
                "text-xs",
                "lg:min-h-0",
                i < currStage ? "text-success" : "text-surface",
              ])}
            >
              {item.text}
            </span>
          </div>
        </a>
      </li>

      {#if i < items.length - 1}
        <hr
          class={clsx([
            "grow",
            "-mt-16",
            "lg:-mt-8",
            "min-w-8",
            i < currStage ? "border-success" : "border-primary-light-50",
          ])}
        />
      {/if}
    {/each}
  </ol>

  <div class="group my-2">
    <Button variant="ghost" href={Routes.HowItWorks} size="sm">
      <MaterialIcon color="fill-surface">
        <Help />
      </MaterialIcon>

      <small class="group-hover:text-primary"> Explain the process </small>
    </Button>
  </div>
</nav>
