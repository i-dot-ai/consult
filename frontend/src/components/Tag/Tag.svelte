<script lang="ts">
  import clsx from "clsx";

  import { type Snippet } from "svelte";

  interface Props {
    variant?:
      | "default"
      | "dark"
      | "warning"
      | "primary"
      | "primary-light"
      | "success"
      | "error";
    border?: boolean;
    wrap?: boolean;
    children: Snippet;
  }
  let { variant = "default", border, wrap = false, children }: Props = $props();
</script>

<div
  class={clsx([
    "flex",
    "justify-between",
    "items-center",
    "gap-2",
    "rounded-md",
    wrap ? "max-w-full" : "w-max",
    "py-0.5",
    "px-2",
    "text-xs",
    variant === "default" &&
      clsx([
        "bg-surface-light-80",
        "text-surface-dark-50",
        border && "border border-surface-light-50",
      ]),
    variant === "dark" && clsx(["bg-surface-light-50", "text-surface-dark-50"]),
    variant === "primary" && clsx(["bg-primary", "text-white"]),
    variant === "primary-light" &&
      clsx([
        "bg-primary-light-80",
        "text-primary-dark-50",
        "border border-primary-light-80",
      ]),
    variant === "warning" &&
      clsx([
        "text-warning-dark-50",
        "bg-warning-light-80",
        "border border-warning-light-80",
      ]),
    variant === "success" &&
      clsx([
        "text-success-dark-50",
        "bg-success-light-80",
        "border border-success-light-80",
      ]),
    variant === "error" &&
      clsx([
        "text-error-dark-50",
        "bg-error-light-80",
        "border border-error-light-80",
      ]),
  ])}
>
  {@render children()}
</div>
