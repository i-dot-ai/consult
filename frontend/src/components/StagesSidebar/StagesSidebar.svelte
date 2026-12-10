<script lang="ts">
  import clsx from "clsx";

  import { type Component } from "svelte";

  import MaterialIcon from "../MaterialIcon.svelte";
  import Check from "../svg/material/Check.svelte";
  import Title from "../Title.svelte";
  import Link from "../Link.svelte";

  export interface StagesSidebarItem {
    text: string;
    status: "done" | "current" | "future";
    url?: string;
    Icon?: Component;
  }

  export interface Props {
    title: string;
    items: StagesSidebarItem[];
    variant?: "stages" | "steps";
  }

  let { title, items, variant = "stages" }: Props = $props();

  const currentItemIndex = $derived(
    items.findIndex((item) => item.status === "current"),
  );
  const currentItem = $derived(
    currentItemIndex >= 0 ? items[currentItemIndex] : null,
  );

  function getMobileText() {
    let result = "";

    if (variant === "stages") {
      result += "Stage ";
    }
    if (variant === "steps") {
      result += "Step ";
    }

    result += `${currentItemIndex + 1} of ${items.length}`;

    if (variant === "stages") {
      result += `: ${currentItem?.text || ""}`;
    }

    return result;
  }
</script>

<div class="hidden md:block">
  <Title level={2}>
    <span class="text-surface uppercase text-sm">{title}</span>
  </Title>

  <ul class="flex flex-col gap-4 mt-4">
    {#each items as item, i (i)}
      {@const displayNumber = i + 1}

      <li class="flex items-start gap-2">
        <div
          class={clsx([
            "rounded-full w-6 h-6 flex items-center justify-center shrink-0",
            item.status === "done" && "bg-success",
            item.status === "current" &&
              "bg-plain-dark text-white border border-plain-dark",
            item.status === "future" &&
              "bg-white text-surface border border-surface",
          ])}
        >
          {#if item.status === "done"}
            <div
              class="bg-success rounded-full w-6 h-6 flex items-center justify-center"
              data-testid="check-icon"
            >
              <MaterialIcon color="fill-white" size="1.1rem">
                <Check />
              </MaterialIcon>
            </div>
          {:else}
            <span data-testid={`number-display-${displayNumber}`}
              >{displayNumber}</span
            >
          {/if}
        </div>

        {#if item.url && item.status === "done"}
          <Link href={item.url}>
            <span class="ruby">
              {item.text}

              {#if item.Icon}
                <MaterialIcon color="fill-surface">
                  <item.Icon />
                </MaterialIcon>
              {/if}
            </span>
          </Link>
        {:else}
          <p
            class={clsx([
              "ruby",
              item.status === "done" && "text-surface-dark-25",
              item.status === "current" && "text-plain-dark font-[500]",
              item.status === "future" && "text-surface",
            ])}
          >
            {item.text}

            {#if item.Icon}
              <MaterialIcon color="fill-surface">
                <item.Icon />
              </MaterialIcon>
            {/if}
          </p>
        {/if}
      </li>
    {/each}
  </ul>
</div>

<div class="block md:hidden text-surface text-xs uppercase">
  {getMobileText()}
</div>
