<script>
  import MaterialIcon from "../../MaterialIcon.svelte";
  import Button from "./Button.svelte";

  let {
    variant,
    highlighted,
    highlightVariant,
    disabled,
    handleClick,
    children,
    Icon,
  } = $props();
</script>

<Button {variant} {highlighted} {highlightVariant} {disabled} {handleClick}>
  <span class="flex justify-between items-center gap-2">
    {#if Icon}
      <MaterialIcon>
        <Icon />
      </MaterialIcon>
    {/if}
    {@render children()}
  </span>
</Button>
