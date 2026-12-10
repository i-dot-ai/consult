<script lang="ts">
  import Link from "../../Link.svelte";
  import MaterialIcon from "../../MaterialIcon.svelte";
  import ArrowForward from "../../svg/material/ArrowForward.svelte";
  import Title from "../../Title.svelte";
  import OutsideConsultTag from "../OutsideConsultTag/OutsideConsultTag.svelte";

  export interface Props {
    backUrl: string;
    backText: string;
    title: string;
    isExternal?: boolean;
  }

  let { backText, backUrl, title, isExternal }: Props = $props();
</script>

<div>
  <Link href={backUrl}>
    <div class="flex items-center gap-1">
      <div class="rotate-180">
        <MaterialIcon color="fill-plain-dark">
          <ArrowForward />
        </MaterialIcon>
      </div>

      {backText}
    </div>
  </Link>

  <div class="mt-4">
    <Title level={1}>
      <span class="font-[500] text-4xl">
        {title}
      </span>
    </Title>
  </div>

  {#if isExternal}
    <div class="my-4" data-testid="external-tag">
      <OutsideConsultTag />
    </div>
  {/if}
</div>
