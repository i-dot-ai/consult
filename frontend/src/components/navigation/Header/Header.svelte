<script lang="ts">
  import clsx from "clsx";

  import { slide } from "svelte/transition";

  import { Routes } from "../../../global/routes";
  import { handleEscKeyPress } from "../../../global/utils";

  import MaterialIcon from "../../MaterialIcon.svelte";
  import ChevronRight from "../../svg/material/ChevronRight.svelte";
  import Menu from "../../svg/material/Menu.svelte";
  import OpenInNew from "../../svg/material/OpenInNew.svelte";
  import Button from "../../inputs/Button/Button.svelte";
  import WithExternalClick from "../../WithExternalClick/WithExternalClick.svelte";

  import type { Props } from "./types";
  import ConsultLogo from "../../svg/ConsultLogo.svelte";

  interface NavButtonOptions {
    label?: string;
    url?: string;
    external?: boolean;
    tabindex?: number;
    centered?: boolean;
  }

  const {
    title,
    subtitle = "",
    pathParts = [],
    icon = ConsultLogo,
    navItems = [{ label: "Home", url: "/", external: false }],
    endItems,
    showTitle = true,
  }: Props = $props();

  let activeSubmenu = $state();
  let mobileExpanded = $state(false);
  let IconComponent = $derived(icon);

  $effect(() => {
    addListeners();
    return () => removeListeners();
  });

  function addListeners() {
    window.addEventListener("keydown", handleEscPress);
  }
  function removeListeners() {
    window.removeEventListener("keydown", handleEscPress);
  }

  function handleEscPress(e: KeyboardEvent) {
    handleEscKeyPress(e, () => (activeSubmenu = null));
  }

  function handleOutsideClick(e: MouseEvent) {
    if (!(e.target as HTMLElement).closest(".nav-button")) {
      activeSubmenu = null;
    }
  }

  function getPathText(i: number, subtitle: string, pathPart: string) {
    return `${i === 0 && !subtitle ? "" : "/"} ${pathPart}`;
  }
</script>

{#snippet navButton({
  label,
  url,
  external,
  tabindex,
  centered,
}: NavButtonOptions = {})}
  <div class="hover:text-primary">
    <Button
      variant="ghost"
      fullWidth={true}
      size="sm"
      href={url || ""}
      target={external ? "_blank" : undefined}
      rel={external ? "noopener noreferrer" : undefined}
      {tabindex}
    >
      <span
        class={clsx([
          "whitespace-nowrap",
          "text-center",
          "md:text-left",
          "py-1",
          "md:py-0",
          "w-full",
          "flex",
          "items-center",
          "gap-1",
          centered && "justify-center",
        ])}
      >
        {label || ""}
        {#if external}
          <MaterialIcon size="0.8rem" color="fill-current">
            <OpenInNew />
          </MaterialIcon>
        {/if}
      </span>
    </Button>
  </div>
{/snippet}

{#snippet navigation({ isMobile }: { isMobile: boolean })}
  <nav
    transition:slide
    aria-label="App navigation"
    class={isMobile ? "block md:hidden" : "hidden md:block"}
    data-testid={isMobile ? "mobile-nav" : "desktop-nav"}
  >
    <ol class={clsx([!isMobile && "flex items-center gap-4"])}>
      {#each navItems as navItem, i (i)}
        {@const id = "link-" + navItem.label.toLowerCase().replaceAll(" ", "-")}
        {@const expanded = activeSubmenu === id}

        <li class={isMobile ? "w-full" : "relative"}>
          {#if Array.isArray(navItem.children) && navItem.children.length > 0}
            <WithExternalClick onExternalClick={handleOutsideClick}>
              <button
                class={clsx([
                  "nav-button",
                  "flex",
                  "items-center",
                  "justify-center",
                  "gap-0.5",
                  "focus-highlighted",
                  isMobile &&
                    clsx([
                      "group",
                      "w-full",
                      "hover:bg-surface-light-95",
                      "hover:text-primary!",
                    ]),
                ])}
                aria-expanded={expanded ? "true" : "false"}
                aria-controls={id}
                onclick={() => {
                  if (activeSubmenu === id) {
                    activeSubmenu = null;
                  } else {
                    activeSubmenu = id;
                  }
                }}
              >
                {#if isMobile}
                  <div
                    class={clsx([
                      "flex",
                      "items-center",
                      "justify-center",
                      "gap-0.5",
                      "w-full",
                      "-mr-4",
                      "p-2",
                      "text-sm",
                      "text-center",
                      "text-surface-dark-25",
                      "transition-colors",
                      "whitespace-nowrap",
                      "hover:text-primary",
                    ])}
                  >
                    {navItem.label}

                    <div
                      class={clsx([
                        "transition-transform",
                        expanded && "rotate-90",
                      ])}
                    >
                      <MaterialIcon size="0.9rem" color="fill-surface">
                        <ChevronRight />
                      </MaterialIcon>
                    </div>
                  </div>
                {:else}
                  <span
                    class={clsx([
                      "block",
                      "text-sm",
                      "text-surface-dark-25",
                      "hover:text-primary",
                      "transition-colors",
                      "whitespace-nowrap",
                    ])}
                  >
                    {navItem.label}
                  </span>

                  <div class="rotate-90">
                    <MaterialIcon size="0.9rem" color="fill-surface">
                      <ChevronRight />
                    </MaterialIcon>
                  </div>
                {/if}
              </button>
            </WithExternalClick>

            {#if activeSubmenu === id || !isMobile}
              <ol
                transition:slide={{ duration: isMobile ? 300 : 0 }}
                {id}
                class={clsx([
                  !isMobile &&
                    clsx([
                      "absolute",
                      "top-6",
                      "right-0",
                      "z-10",
                      "border",
                      "border-surface-light-95",
                      "rounded-sm",
                      "bg-white",
                      "shadow-lg",
                      "transition-opacity",
                      !expanded && "pointer-events-none",
                      expanded ? "opacity-100" : "opacity-0",
                    ]),
                ])}
              >
                {#each navItem.children as subItem, i (i)}
                  <li>
                    {@render navButton({
                      label: subItem.label,
                      url: subItem.url,
                      external: subItem.external,
                      tabindex: activeSubmenu === id ? 0 : -1,
                    })}
                  </li>
                {/each}
              </ol>
            {/if}
          {:else}
            {@render navButton({
              label: navItem.label,
              url: navItem.url,
              external: navItem.external,
              centered: true,
            })}
          {/if}

          {#if isMobile}
            <hr />
          {/if}
        </li>
      {/each}
    </ol>
  </nav>
{/snippet}

<header class="w-full">
  <div
    class={clsx([
      "flex",
      "border-b",
      "border-surface-light-80",
      "p-2",
      "flex-wrap",
      "justify-around",
      "gap-y-4",
      "md:justify-between",
    ])}
  >
    <div class={clsx(["flex", "items-center", "gap-2"])}>
      <a
        href={Routes.Home}
        class="block flex items-center gap-2 focus-highlighted"
        aria-label={title || "Logo"}
      >
        <div
          class={clsx(["flex", "justify-center", "items-center"])}
          aria-hidden="true"
        >
          <IconComponent />
        </div>

        {#if showTitle}
          <span class="font-medium">
            {title}
          </span>
        {/if}
      </a>

      <!-- Divider only renders when there's text after -->
      {#if subtitle || pathParts.length > 0}
        <div
          class={clsx([
            "inline-block",
            "min-h-4",
            "mx-2",
            "border-l",
            "border-surface-light-50",
            "self-stretch",
          ])}
        ></div>
      {/if}

      <p class="flex flex-wrap">
        <span class="text-sm text-surface-dark-25">
          {subtitle}
        </span>

        <!-- Breadcrumb parts -->
        {#each pathParts as pathPart, i (i)}
          <span class={clsx(["mr-1", "text-xs", "text-surface"])}>
            <!--
              Only add slash to first item if subtitle is passed to
              avoid having the vertical divider and slash side by side
            -->
            {getPathText(i, subtitle, pathPart)}
          </span>
        {/each}
      </p>
    </div>

    <div class="ml-4 flex items-center md:ml-auto">
      <!-- Mobile menu button -->
      <button
        class={clsx([
          "block",
          "md:hidden",
          "p-1",
          "rounded-sm",
          "border",
          "border-surface-light-80",
          "transition-colors",
          "hover:bg-surface-light-95",
          "focus-highlighted",
        ])}
        data-testid="mobile-menu-button"
        onclick={() => (mobileExpanded = !mobileExpanded)}
      >
        <MaterialIcon size="1.5rem" color="fill-surface">
          <Menu />
        </MaterialIcon>
      </button>

      <!-- Desktop nav links -->
      {@render navigation({ isMobile: false })}

      <!-- Extra items to render at the end -->
      {#if endItems}
        <div class="mx-1">
          {@render endItems()}
        </div>
      {/if}
    </div>
  </div>

  {#if mobileExpanded}
    <!-- Mobile nav links -->
    {@render navigation({ isMobile: true })}
  {/if}
</header>
