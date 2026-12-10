<script lang="ts">
  import clsx from "clsx";

  export let type: string | undefined = undefined;
  export let title: string = "";
  export let variant:
    | "default"
    | "gray"
    | "primary"
    | "ghost"
    | "approve"
    | "outline"
    | "warning"
    | "danger"
    | "danger-outline"
    | "dot"
    | "text" = "default";
  export let size: "xs" | "sm" | "md" | "lg" | "xl" = "md";
  export let highlighted: boolean = false;
  export let highlightVariant: "dark" | "light" | "approve" | "none" = "dark";
  export let handleClick: (e: MouseEvent) => void = () => {};
  export let disabled: boolean = false;
  export let fullWidth: boolean = false;
  export let testId: string = "";
  export let href: string | undefined = undefined;
  export let target: string | undefined = undefined;
  export let rel: string | undefined = undefined;
  export let ariaControls: string | undefined = undefined;
  export let ariaLabel: string | undefined = undefined;
  export let ariaExpanded: boolean | undefined = undefined;
  export let ariaCurrent: "page" | undefined = undefined;
  export let noPadding: boolean = false;
  export let fixedHoverColor: boolean = false;
  export let tabindex: number | undefined = undefined;
  export let justify: "left" | "center" | "right" = "center";
</script>

<svelte:element
  this={href ? "a" : "button"}
  role={href ? "link" : "button"}
  {type}
  title={title || undefined}
  data-variant={variant}
  tabindex={tabindex || 0}
  {href}
  {target}
  {rel}
  class={clsx([
    fullWidth && "w-full",
    `text-${size}`,
    "cursor-pointer",
    "rounded-md",
    !noPadding &&
      variant !== "dot" &&
      clsx([size === "xs" ? "py-0.5" : "py-1"]),
    !noPadding && variant !== "dot" && clsx([size === "xs" ? "px-1" : "px-2"]),
    "border",
    justify === "left" && "text-start",
    justify === "right" && "text-end",
    variant === "default" && "border-surface-light-50 bg-white",
    variant === "gray" && "border-surface-light-50 bg-surface-light-95",
    variant === "primary" && "border-surface-light-50 bg-primary text-white",
    variant === "approve" && "border-surface-light-50 bg-success text-white",
    variant === "warning" &&
      clsx([
        disabled ? "border-surface-light-50" : "border-warning-light-50",
        "bg-warning-light-95",
      ]),
    variant === "danger" &&
      clsx([
        disabled ? "border-surface-light-50" : "border-error",
        "bg-error text-white",
      ]),
    variant === "danger-outline" &&
      clsx([
        disabled ? "border-surface-light-50" : "border-error",
        "bg-transparent text-error",
      ]),
    variant === "ghost" &&
      clsx([
        disabled ? "border-surface-light-50" : "border-transparent",
        "hover:bg-surface-light-80",
      ]),
    variant === "dot" && "border-transparent text-surface",
    variant === "outline" &&
      clsx([
        "bg-transparent",
        "border",
        disabled ? "border-surface-light-50" : "border-primary",
        "text-primary",
      ]),
    variant === "text" && "underline border-0 p-0",
    "transition-colors",
    "duration-300",
    "self-start",
    noPadding ? "block" : "inline-flex",
    "gap-1",
    "items-center",
    variant === "dot"
      ? clsx([highlightVariant === "approve" && "hover:text-success"])
      : clsx([
          variant === "warning" && "hover:bg-warning-light-80",
          variant === "danger" && "hover:bg-error-dark-25",
          variant === "danger-outline" && "hover:bg-error-light-95",
          variant === "text" && "hover:text-primary",
          variant !== "warning" &&
            variant !== "danger" &&
            variant !== "danger-outline" &&
            variant !== "text" &&
            variant !== "primary" &&
            variant !== "approve" &&
            "hover:bg-surface-light-80",
        ]),
    fixedHoverColor && "fixed-hover-color",
    variant === "primary" && "hover:bg-primary-dark-25",
    variant === "approve" && "hover:bg-success-dark-25",

    "hover:active:translate-y-[1px]",
    "hover:active:brightness-90",

    disabled &&
      clsx([
        "disabled",
        variant !== "text" && "disabled:bg-surface-light-80",
        "disabled:text-surface",
        "disabled:cursor-not-allowed",
        "disabled:hover:active:translate-y-0",
        "disabled:hover:active:brightness-100",
        variant !== "text" &&
          clsx([
            "disabled:hover:bg-surface-light-80",
            "disabled:hover:border-surface-light-50",
          ]),
        "disabled:hover:text-surface",
      ]),

    highlighted &&
      !disabled &&
      variant !== "dot" &&
      clsx([
        highlightVariant === "dark" &&
          "bg-surface-dark-25! text-white hover:bg-surface-dark-50!",
        highlightVariant === "light" &&
          "border border-primary-light-80 bg-primary-light-95! text-surface-dark-25 hover:bg-primary-light-80",
        highlightVariant === "approve" &&
          "border-success text-success hover:bg-success",
      ]),

    highlighted &&
      !disabled &&
      variant === "dot" &&
      clsx([highlightVariant === "approve" && "text-success"]),

    "focus-highlighted",
  ])}
  {disabled}
  on:click={handleClick}
  aria-pressed={highlighted !== undefined
    ? highlighted
      ? "true"
      : "false"
    : undefined}
  aria-label={ariaLabel}
  aria-expanded={ariaExpanded}
  aria-current={ariaCurrent}
  aria-controls={ariaControls}
  data-testid={testId ? testId : undefined}
>
  {#if variant === "dot"}
    •
  {:else}
    <slot />
  {/if}
</svelte:element>

<style>
  *:is(button, a)[data-variant="danger"]:not(.disabled):hover :global(svg) {
    fill: white;
  }
  *:is(button, a)[data-variant="danger-outline"]:not(.disabled):hover
    :global(svg) {
    fill: var(--color-error);
  }
  *:is(button, a)[data-variant="ghost"]:not(.disabled):not(
      .fixed-hover-color
    ):hover
    :global(svg) {
    fill: var(--color-primary);
  }
</style>
