<script lang="ts">
  import clsx from "clsx";

  import MaterialIcon from "../MaterialIcon.svelte";
  import ProgressActivity from "../svg/material/ProgressActivity.svelte";

  interface Props {
    size: string;
  }

  let { size = "3rem" }: Props = $props();
</script>

<div
  class={clsx([
    "animate-spin",
    "[animation-timing-function:ease-in-out]",
    "w-max",
    "m-auto",
  ])}
  data-testid="loading-indicator"
>
  <MaterialIcon color="fill-surface-light-50" {size}>
    <ProgressActivity />
  </MaterialIcon>
</div>
