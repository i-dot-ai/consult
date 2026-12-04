<script lang="ts" generics="T">
  // Using melt-ui combobox
  // Docs: https://www.melt-ui.com/docs/builders/combobox

  import clsx from "clsx";

  import {
    createCombobox,
    melt,
    type ComboboxOptionProps,
  } from "@melt-ui/svelte";

  import { fly } from "svelte/transition";
  import MaterialIcon from "../MaterialIcon.svelte";
  import Check from "../svg/material/Check.svelte";
  import KeyboardArrowDown from "../svg/material/KeyboardArrowDown.svelte";
  import Search from "../svg/material/Search.svelte";
  import type { SearchableSelectOption } from "../../global/types";

  export let id: string = "searchable-select";
  export let label: string = "";
  export let hideLabel: boolean = false;
  export let handleChange: (
    option: SearchableSelectOption<T>,
  ) => void = () => {};
  export let options: SearchableSelectOption<unknown>[] = [];
  export let selectedValues: unknown[] = [];
  export let hideArrow: boolean = false;
  export let placeholder: string = "Select themes...";
  export let notFoundMessage: string = "No results found";

  const toOption = (
    option: SearchableSelectOption<unknown>,
  ): ComboboxOptionProps<SearchableSelectOption<unknown>> => ({
    value: option,
    label: option.label,
    disabled: option.disabled,
  });

  const {
    elements: { menu, input, option: meltOption, label: meltLabel },
    states: { open, inputValue, touchedInput },
  } = createCombobox<SearchableSelectOption<T>>({
    onSelectedChange: ({ next }) => {
      if (next) {
        handleChange(next.value);
      }
      return next;
    },
    forceVisible: true,
    ids: {
      trigger: id,
      menu: `${id}-menu`,
      label: `${id}-label`,
    },
  });

  $: if (!$open) {
    $inputValue = "";
  }

  $: filteredOptions = $touchedInput
    ? options.filter((option) => {
        return (
          option.label
            .toLowerCase()
            .includes($inputValue.toLowerCase().trim()) ||
          (option.description &&
            option.description
              .toLowerCase()
              .includes($inputValue.toLowerCase().trim()))
        );
      })
    : options;
</script>

<div class="flex flex-col gap-1">
  <label use:melt={$meltLabel} class={hideLabel ? "sr-only" : undefined}>
    <span class="text-sm font-medium text-surface-dark-50">
      {label}
    </span>
  </label>

  <div class="relative">
    <div class="absolute left-2 top-1/2 -translate-y-1/2">
      <MaterialIcon color="fill-surface-light-25">
        <Search />
      </MaterialIcon>
    </div>
    <input
      use:melt={$input}
      class={clsx([
        "w-full",
        "leading-8",
        "flex",
        "items-center",
        "justify-between",
        "rounded-sm",
        "bg-white",
        "px-3",
        "pr-12",
        "text-black",
        "border",
        "border-surface-light-50",
        "pl-8",
        "focus-highlighted-outline",
      ])}
      {placeholder}
    />
    {#if !hideArrow}
      <div
        class={clsx([
          "absolute",
          "right-2",
          "top-1/2",
          "z-10",
          "-translate-y-1/2",
          "text-surface-dark-50",
          "transition-transform",
          "-rotate-90",
          "pointer-events-none",
          $open && "rotate-0",
        ])}
      >
        <MaterialIcon color="fill-surface-dark-25">
          <KeyboardArrowDown />
        </MaterialIcon>
      </div>
    {/if}
  </div>
</div>

{#if $open}
  <ul
    class={clsx([
      "z-10",
      "flex",
      "max-h-[300px]",
      "flex-col",
      "overflow-hidden",
      "rounded-sm",
      "shadow-sm",
    ])}
    use:melt={$menu}
    transition:fly={{ duration: 150, y: -5 }}
  >
    <!-- svelte-ignore a11y-no-noninteractive-tabindex -->
    <div
      class={clsx([
        "flex",
        "max-h-full",
        "flex-col",
        "gap-0",
        "overflow-y-auto",
        "bg-white",
        "px-2",
        "py-2",
        "text-black",
      ])}
      tabindex="0"
    >
      {#each filteredOptions as option, index (index)}
        <li
          use:melt={$meltOption(toOption(option))}
          class={clsx([
            "relative",
            "cursor-pointer",
            "scroll-my-2",
            "rounded-md",
            "py-2",
            "pl-4",
            "pr-4",
            "hover:bg-surface-light-95",
            "data-highlighted:bg-surface-light-80",
            "data-highlighted:text-surface-dark-50",
            "data-disabled:opacity-50",
          ])}
          data-testid="searchable-select-option"
        >
          {#if selectedValues.includes(option.value)}
            <div
              class="check absolute left-2 top-1/2 z-10 text-surface-dark-50"
            >
              <MaterialIcon color="fill-surface-dark-25">
                <Check />
              </MaterialIcon>
            </div>
          {/if}
          <div class="pl-4">
            <span class="font-medium">
              {option.label}
            </span>
            {#if option.description}
              <span class="block text-sm opacity-75">
                {option.description}
              </span>
            {/if}
          </div>
        </li>
      {:else}
        <li class="relative cursor-pointer rounded-md py-1 pl-8 pr-4">
          {notFoundMessage}
        </li>
      {/each}
    </div>
  </ul>
{/if}

<style lang="postcss">
  @reference "../../styles/global.css";

  .check {
    @apply absolute left-2 top-1/2 text-surface;
    translate: 0 calc(-50% + 1px);
  }
</style>
