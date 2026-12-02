<script lang="ts">
  interface Props {
    length: number;
  }

  let { length = 5 }: Props = $props();
</script>

<span
  class="blink w-max select-none bg-surface-light-80 text-surface-light-80"
  aria-hidden="true"
>
  {"SKELETON ".repeat(length)}
</span>
