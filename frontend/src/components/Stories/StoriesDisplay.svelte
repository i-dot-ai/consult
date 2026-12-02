<script lang="ts">
  import clsx from "clsx";

  import { createRawSnippet, onDestroy, onMount } from "svelte";
  import fetchMock from "fetch-mock";

  import CodeMirror from "svelte-codemirror-editor";
  import { json } from "@codemirror/lang-json";

  import Panel from "../dashboard/Panel/Panel.svelte";
  import Title from "../Title.svelte";
  import TextInput from "../inputs/TextInput/TextInput.svelte";
  import Switch from "../inputs/Switch/Switch.svelte";
  import Button from "../inputs/Button/Button.svelte";
  import Select from "../inputs/Select/Select.svelte";
  import Tag from "../Tag/Tag.svelte";
  import MaterialIcon from "../MaterialIcon.svelte";
  import Fullscreen from "../svg/material/Fullscreen.svelte";

  import stories from "./stories.ts";
  import { mockRoute, toTitleCase } from "../../global/utils.ts";
  import { queryClient } from "../../global/queryClient.ts";
  import Textarea from "../inputs/Textarea/Textarea.svelte";
  import Accordion from "../Accordion/Accordion.svelte";

  const getSelectedUrlParam = () => {
    return Object.fromEntries(new URLSearchParams(window.location.search))
      .selected;
  };

  const handlePopState = () => {
    selected = getSelectedUrlParam();
  };

  let selected = $state(getSelectedUrlParam());
  let currStory = $state(stories.find((story) => story.name === selected));
  let currStoryTab = $state("interactive");
  let searchQuery = $state("");

  $effect(() => {
    // if currStory is declared with derived instead of state
    // prop values do not trigger reactive updates
    // therefore this effect rune is needed
    currStory = stories.find((story) => story.name === selected);
  });

  let componentProps: unknown = $derived.by(() => {
    let props: Record<string, unknown> = {};
    currStory?.props.forEach((prop) => {
      props[prop.name] = prop.value;
    });
    return props;
  });
  let storyTab = $derived(
    currStory?.stories.find((story) => story.name === currStoryTab),
  );
  let panel: HTMLElement;

  onMount(() => {
    window.addEventListener("popstate", handlePopState);
  });

  onDestroy(() => {
    window.removeEventListener("popstate", handlePopState);
  });

  const categories = [...new Set(stories.map((story) => story.category))];
  let storiesToDisplay = $derived(
    stories.filter((story) =>
      story.name?.toLowerCase().includes(searchQuery.toLowerCase()),
    ),
  );
  let categoriesToDisplay = $derived(
    categories.filter((category) =>
      storiesToDisplay.some((story) => story.category === category),
    ),
  );

  $effect.pre(() => {
    const mocks = storyTab?.mocks || currStory?.mocks;
    if (mocks) {
      fetchMock.removeRoutes();

      mocks.forEach((mock) => {
        mockRoute(mock);
      });
    } else {
      fetchMock.unmockGlobal();
    }

    queryClient.resetQueries();
  });
</script>

<div class="grid grid-cols-4 gap-8">
  <aside class="sticky top-4 col-span-1 h-[80vh]">
    <Panel border={true} bg={false}>
      <div class="mb-4">
        <TextInput
          id="story-search"
          variant="search"
          placeholder="Search stories"
          value={searchQuery}
          setValue={(newVal) => (searchQuery = newVal.trim())}
        />
      </div>

      <ul class="flex flex-col gap-2">
        {#if storiesToDisplay.length === 0}
          <li>
            <p class="text-center text-surface">No matching stories</p>
          </li>
        {/if}

        {#each categoriesToDisplay as category (category)}
          <li>
            <Accordion variant="ghost" initialExpanded={true}>
              {#snippet title()}
                <h2 class="font-medium">{category || "General"}</h2>
              {/snippet}

              {#snippet content()}
                {#each storiesToDisplay.filter((story) => story.category === category) as story (category + story.name)}
                  <a
                    href={`/stories?selected=${story.name}`}
                    class={clsx([
                      "block",
                      "w-full",
                      "h-full",
                      "ml-2",
                      "px-2",
                      "py-1",
                      "rounded-lg",
                      "transition-colors",
                      "hover:bg-surface-light-95",
                      currStory?.name === story.name
                        ? "text-primary hover:text-primary"
                        : "text-surface hover:text-primary",
                      "focus-highlighted",
                    ])}
                    onclick={(e) => {
                      e.preventDefault();
                      selected = story.name;
                      currStoryTab = "interactive";
                      const newurl = `${window.location.protocol}//${window.location.host}${window.location.pathname}?selected=${story.name}`;
                      window.history.pushState({ path: newurl }, "", newurl);
                    }}
                  >
                    {story.name}
                  </a>
                {/each}
              {/snippet}
            </Accordion>
          </li>
        {/each}
      </ul>
    </Panel>
  </aside>

  <div class="col-span-3 bg-white" bind:this={panel}>
    <Panel>
      {#if currStory}
        {@const StoryComponent = currStory.component}

        <div>
          <div class="mb-4 flex items-center justify-between">
            <div class="font-medium">
              <Title level={2} text={currStory.name} />
            </div>

            <Button size="xs" handleClick={() => panel?.requestFullscreen()}>
              <span class="ml-1 mr-1">Fullscreen</span>

              <MaterialIcon color="fill-surface">
                <Fullscreen />
              </MaterialIcon>
            </Button>
          </div>

          <ul>
            {#each [{ name: "interactive" }, ...currStory.stories] as story (story.name)}
              <li>
                <Button
                  variant="ghost"
                  fullWidth={true}
                  handleClick={() => (currStoryTab = story.name)}
                  highlighted={currStoryTab === story.name}
                  highlightVariant="primary"
                >
                  <span class="w-full text-center"
                    >{toTitleCase(story.name)}</span
                  >
                </Button>

                <hr />
              </li>
            {/each}
          </ul>
        </div>

        {#if currStory.stories.length === 0}
          <hr class="my-4" />
        {/if}

        <div class="mt-4">
          {#if currStoryTab !== "interactive" && storyTab}
            {#key currStoryTab}
              <StoryComponent {...storyTab.props as object} />
            {/key}
          {:else}
            <StoryComponent {...componentProps as object} />

            <hr class="my-4" />

            <div class="mt-4 pl-4">
              <h3 class="text-surface">Props</h3>

              {#each currStory.props as prop (prop.name)}
                {@const inputId = `input-${prop.name.toLowerCase().replaceAll(" ", "-")}`}

                {#if ["number", "text", "bool", "select", "json", "html", "func"].includes(prop.type)}
                  <div class="mb-1">
                    <Title level={4} text={prop.name} />
                  </div>
                {/if}

                {#if prop.type === "number"}
                  <input
                    id={inputId}
                    class="rounded-lg border border-surface-light-50 p-2 focus-highlighted-outline"
                    type="number"
                    value={(prop.value as string).toString()}
                    oninput={(e) => {
                      prop.value = parseInt(
                        (e?.target as unknown as { value: string })?.value,
                      );
                    }}
                  />
                {:else if prop.type === "text"}
                  <TextInput
                    id={inputId}
                    label={prop.name}
                    hideLabel={true}
                    value={prop.value! as string}
                    setValue={(newVal) => (prop.value = newVal)}
                  />
                {:else if prop.type === "bool"}
                  <Switch
                    id={inputId}
                    label={prop.name}
                    hideLabel={true}
                    value={prop.value as boolean}
                    handleChange={(newVal) => (prop.value = newVal)}
                  />
                {:else if prop.type === "select"}
                  <Select
                    id={inputId}
                    label={prop.name}
                    hideLabel={true}
                    value={prop.value}
                    items={prop.options! as { value: unknown; label: string }[]}
                    onchange={(nextVal) => {
                      if (!nextVal) {
                        return;
                      }
                      prop.value = nextVal;
                    }}
                  />
                {:else if prop.type === "json"}
                  <CodeMirror
                    value={JSON.stringify(prop.value, null, 2)}
                    lang={json()}
                    onchange={(newVal) => {
                      try {
                        prop.value = JSON.parse(newVal);
                      } catch {
                        // Do nothing, invalid JSON
                      }
                    }}
                  />
                {:else if prop.type === "html"}
                  <CodeMirror
                    value={prop.rawHtml}
                    lang={json()}
                    onchange={(newVal) => {
                      // return if not valid html
                      const doc = document.createElement("div");
                      doc.innerHTML = newVal;
                      if (!newVal || doc.innerHTML !== newVal) {
                        return;
                      }

                      prop.value = createRawSnippet(() => ({
                        render: () => newVal,
                      }));
                      prop.rawHtml = newVal;
                    }}
                  />
                {:else if prop.type === "func"}
                  <Tag>
                    <span class="italic">
                      Function: {prop.schema || "No schema provided"}
                    </span>
                  </Tag>
                {:else}
                  <div class="flex gap-2 items-center">
                    <p>{prop.name}:</p>
                    <Tag>{prop.type}</Tag>
                  </div>
                {/if}
              {/each}

              {#if currStory.mocks}
                <hr class="my-4" />

                <h3 class="text-surface">Mocks</h3>

                {#each currStory.mocks as currMock, i (i)}
                  <h4 class="text-sm text-surface-dark-25">
                    {currMock.name || "Unnamed Mock"}
                  </h4>

                  {#key currMock}
                    <div class="mocks mb-4 pl-4">
                      <Select
                        id={(currMock.name || "mock") + "-status"}
                        label="Status:"
                        hideLabel={false}
                        value={(currMock.status || 200).toString()}
                        items={[
                          { value: "200", label: "Success" },
                          { value: "400", label: "Bad Request" },
                          { value: "500", label: "Server Error" },
                        ]}
                        onchange={(nextVal) => {
                          if (!nextVal) {
                            return;
                          }
                          currMock.status = parseInt(nextVal as string);
                        }}
                      />

                      <hr class="mb-2 mt-4" />

                      <Textarea
                        id={(currMock.name || "mock") + "-body"}
                        label="Body"
                        value={JSON.stringify(currMock.body || "")}
                        setValue={(newValue) => {
                          try {
                            currMock.body = JSON.parse(newValue);
                          } catch {
                            // JSON not valid, do nothing
                          }
                        }}
                      />
                    </div>
                  {/key}
                {/each}
              {/if}
            </div>
          {/if}
        </div>
      {:else}
        <p class="my-8 text-center text-surface">
          Please select a component to view
        </p>
      {/if}
    </Panel>
  </div>
</div>

<style>
  :global(div[data-testid="panel-component"]) {
    overflow-y: auto;
  }
  :global(.mocks label) {
    font-size: 0.9rem;
  }
</style>
