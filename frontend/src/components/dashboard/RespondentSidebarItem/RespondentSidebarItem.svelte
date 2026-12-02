<script lang="ts">
  import clsx from "clsx";

  import { slide } from "svelte/transition";
  import type { Component } from "svelte";

  import MaterialIcon from "../../MaterialIcon.svelte";
  import Button from "../../inputs/Button/Button.svelte";
  import EditSquare from "../../svg/material/EditSquare.svelte";
  import TextInput from "../../inputs/TextInput/TextInput.svelte";
  import Check from "../../svg/material/Check.svelte";
  import Close from "../../svg/material/Close.svelte";

  export interface Props {
    title: string;
    subtitle: string;
    Icon?: Component;
    editable?: boolean;
    updateSubtitle?: (newSubtitle: string) => void;
    testId?: string;
  }

  let {
    title = "",
    subtitle = "",
    Icon,
    editable = false,
    updateSubtitle = () => {},
    testId,
  }: Props = $props();

  let stagedSubtitle = $state("");
  let editing: boolean = $state(false);

  $effect(() => {
    if (!editing) {
      stagedSubtitle = subtitle || "";
    }
  });

  const toggleEditing = () => {
    editing = !editing;
  };
</script>

<div in:slide class="mt-4 flex items-start gap-2 text-xs">
  {#if Icon}
    <div class="h-max rounded-lg bg-surface-light-95 p-1">
      <MaterialIcon size="1.3rem" color="fill-surface-dark-25">
        <Icon />
      </MaterialIcon>
    </div>
  {/if}

  <div class="flex w-full flex-col flex-wrap bg-white">
    <div class="flex items-start justify-between">
      <h3 class="uppercase text-surface">{title}</h3>

      {#if editable}
        <div class="-mt-1">
          <Button
            variant="ghost"
            handleClick={toggleEditing}
            testId="edit-button"
          >
            <MaterialIcon color="fill-surface-dark-25">
              <EditSquare />
            </MaterialIcon>
          </Button>
        </div>
      {/if}
    </div>

    {#if editable && editing}
      <div class="mt-1" transition:slide>
        <TextInput
          id="edit-subtitle-input"
          label="Edit Subtitle"
          hideLabel={true}
          value={stagedSubtitle || ""}
          placeholder="Business or organisation name"
          setValue={(newValue) => (stagedSubtitle = newValue.trim())}
        />
        <div class="mt-3 flex flex-wrap items-center justify-around gap-2">
          <div class="grow">
            <Button
              variant="approve"
              fullWidth={true}
              handleClick={() => {
                updateSubtitle(stagedSubtitle);
                toggleEditing();
              }}
              testId="save-button"
            >
              <div class="flex w-full justify-center gap-2">
                <MaterialIcon color="fill-white">
                  <Check />
                </MaterialIcon>

                Save
              </div>
            </Button>
          </div>
          <div class="grow">
            <Button
              fullWidth={true}
              handleClick={() => toggleEditing()}
              testId="cancel-button"
            >
              <div class="flex w-full justify-center gap-2">
                <MaterialIcon color="fill-surface">
                  <Close />
                </MaterialIcon>

                Cancel
              </div>
            </Button>
          </div>
        </div>
      </div>
    {:else}
      <p class={clsx([!subtitle && "text-surface"])} data-testid={testId}>
        {subtitle || "Add a stakeholder's name"}
      </p>
    {/if}
  </div>
</div>
