<script lang="ts">
  import clsx from "clsx";

  import { handleEnterOrSpacePress } from "../global/utils";

  export let href: string = "";
  export let title: string = "";
  export let ariaLabel: string = "";
  export let variant: "inline" | "block" = "inline";
  export let role: "button" | "link" = "button";
  export let openNewTab: boolean = false;
  export let testId: string = "";
  export let colorVariant: "neutral" | "subtle" | "primary" = "neutral";
</script>

<svelte:element
  this={variant === "inline" ? "a" : "div"}
  class={clsx([
    "transition-colors",
    "duration-300",
    "focus-highlighted",

    variant === "inline" && colorVariant !== "subtle" && "hover:decoration-3",

    variant === "block" && "block",
    variant === "block" && "rounded-xl",
    variant === "block" && "cursor-pointer",
    variant === "block" && "hover:bg-surface-light-80",

    colorVariant !== "subtle" && "underline decoration-1",
    colorVariant === "primary" && "text-primary",
  ])}
  target={openNewTab ? "_blank" : undefined}
  href={variant === "inline" ? href : null}
  aria-label={ariaLabel}
  data-testid={testId || ariaLabel}
  {title}
  tabindex="0"
  {role}
  onclick={variant === "block" ? () => (window.location.href = href) : null}
  onkeypress={(e: KeyboardEvent) =>
    handleEnterOrSpacePress(e, () => (window.location.href = href))}
>
  <slot />
</svelte:element>
