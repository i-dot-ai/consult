<script lang="ts">
  import clsx from "clsx";

  import MaterialIcon from "../MaterialIcon.svelte";
  import Check from "../svg/material/Check.svelte";
  import Title from "../Title.svelte";
  import Link from "../Link.svelte";
  import OpenInNew from "../svg/material/OpenInNew.svelte";

  export interface StagesSidebarItem {
    text: string;
    status: "done" | "current" | "future";
    url?: string;
  }

  export interface Props {
    title: string;
    items: StagesSidebarItem[];
  }

  let {
    title,
    items,
  }: Props = $props();
</script>

<div>
  <Title level={2}>
    <span class="text-surface uppercase text-sm">{title}</span>
  </Title>

  <ul class="flex flex-col gap-4 mt-4">
    {#each items as item, i (i)}
      {@const displayNumber = i + 1}

      <li class="flex items-start gap-2">
        <div class={clsx([
          "rounded-full w-6 h-6 flex items-center justify-center shrink-0",
          item.status === "done" && "bg-success",
          item.status === "current" && "bg-plain-dark text-white border border-plain-dark",
          item.status === "future" && "bg-white text-surface border border-surface",
        ])}>
          {#if item.status === "done"}
            <div class="bg-success rounded-full w-6 h-6 flex items-center justify-center" data-testid="check-icon">
              <MaterialIcon color="fill-white" size="1.1rem">
                <Check />
              </MaterialIcon>
            </div>
          {:else}
            <span data-testid={`number-display-${displayNumber}`}>{displayNumber}</span>
          {/if}
        </div>

        {#if item.url && item.status === "done"}
          <Link href={item.url}>
            <span class="flex items-center gap-1">
              {item.text}
              <MaterialIcon color="fill-surface">
                <OpenInNew />
              </MaterialIcon>
            </span>
          </Link>
        {:else}
          <p class={clsx([
            item.status === "done" && "text-surface-dark-25",
            item.status === "current" && "text-plain-dark font-[500]",
            item.status === "future" && "text-surface",
          ])}>
            {item.text}
          </p>
        {/if}
      </li>
    {/each}
  </ul>
</div>