<script lang="ts">
  // Using melt-ui switch
  // Docs: https://www.melt-ui.com/docs/builders/switch

  import type { Snippet } from "svelte";
  import clsx from "clsx";

  import { createSwitch, melt } from "@melt-ui/svelte";

  interface Props {
    id: string;
    label?: string | Snippet;
    hideLabel?: boolean;
    value: boolean;
    handleChange: (newValue: boolean) => void;
  }

  let {
    id = "",
    label = "",
    hideLabel = false,
    value = false,
    handleChange = () => {},
  }: Props = $props();

  const {
    elements: { root, input },
    states: { checked },
  } = createSwitch({
    onCheckedChange: ({ next }) => {
      handleChange(next);
      return next;
    },
  });

  $effect(() => checked.set(value));
</script>

<div
  class={clsx([
    "flex",
    "items-center",
    !hideLabel && "justify-around",
    "flex-wrap",
    "gap-1",
  ])}
>
  {#if !hideLabel}
    <label
      class="grow cursor-pointer pr-4 leading-none text-surface-dark-50"
      for={id}
      id={`${id}-label`}
    >
      {#if typeof label === "function"}
        {@render label()}
      {:else}
        {label}
      {/if}
    </label>
  {/if}

  <button
    use:melt={$root}
    class={clsx([
      "relative",
      "cursor-pointer",
      "rounded-full",
      "bg-surface-light-50",
      "transition-colors",
      "data-[state=checked]:bg-surface-dark-50",
      "shrink-0",
      "data-[state=checked]:hover:bg-surface-dark-25",
      "hover:bg-surface-light-25",
      "focus-highlighted-outline",
    ])}
    {id}
    aria-labelledby={`${id}-label`}
  >
    <span class="thumb block rounded-full bg-white transition"></span>
  </button>

  <!-- Drop melt's inline style attr: strict style-src blocks it; `hidden` still hides the input. -->
  <input use:melt={$input} style={undefined} />
</div>

<style>
  button {
    --w: 2rem;
    --h: 1rem;
    --padding: 0.125rem;
    width: var(--w);
    height: var(--h);
  }

  .thumb {
    --size: 0.75rem;
    width: var(--size);
    height: var(--size);
    transform: translateX(var(--padding));
  }

  :global([data-state="checked"]) .thumb {
    transform: translateX(calc(var(--w) - var(--size) - var(--padding)));
  }
</style>
