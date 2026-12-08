<script lang="ts">
  import clsx from "clsx";

  import MaterialIcon from "../MaterialIcon.svelte";
  import Check from "../svg/material/Check.svelte";
  import Title from "../Title.svelte";
  import Link from "../Link.svelte";

  export interface Item {
    text: string;
    status: "done" | "current" | "future";
    url?: string;
  }

  export interface Props {
    title: string;
    items: Item[];
  }

  let {
    title,
    items,
  }: Props = $props();
</script>

<div>
  <Title level={2}>
    <span class="text-surface">{title}</span>
  </Title>

  <ul class="flex flex-col gap-4 mt-4">
    {#each items as item, i (i)}
      <li class="flex items-center gap-2">
        <div class={clsx([
          "rounded-full w-6 h-6 flex items-center justify-center",
          item.status === "done" && "bg-success",
          item.status === "current" && "bg-plain-dark text-white border border-plain-dark",
          item.status === "future" && "bg-white text-surface border border-surface",
        ])}>
          {#if item.status === "done"}
            <div class="bg-success rounded-full w-6 h-6 flex items-center justify-center">
              <MaterialIcon color="fill-white" size="1.1rem">
                <Check />
              </MaterialIcon>
            </div>
          {:else}
            <span>{i + 1}</span>
          {/if}
        </div>

        {#if item.url && item.status === "done"}
          <Link href={item.url} ariaLabel={`Go to ${item.url}`}>
            {item.text}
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