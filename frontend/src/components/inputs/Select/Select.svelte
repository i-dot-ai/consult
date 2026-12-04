<script lang="ts" module>
  export interface LabelConfig {
    text: string;
    classes?: string;
    horizontal?: boolean;
  }

  export interface SelectOption<T> {
    value: T;
    label: string;
  }

  export interface Props<T> {
    id: string;
    name?: string;
    label?: string | LabelConfig;
    hideLabel?: boolean;
    items: SelectOption<T>[];
    value?: T;
    disabled?: boolean;
    required?: boolean;
    errorMessage?: string;
    hint?: string;
    onchange?: (value: T | undefined) => void;
  }
</script>

<script lang="ts" generics="T">
  import clsx from "clsx";

  let {
    id,
    name = id,
    label,
    hideLabel = false,
    items,
    value = "" as T,
    disabled = false,
    required = false,
    errorMessage,
    hint,
    onchange,
  }: Props<T> = $props();

  let labelText = $derived(typeof label === "string" ? label : label?.text);
  let labelClasses = $derived(typeof label === "object" ? label?.classes : "");
  let labelHorizontal = $derived(
    typeof label === "object" && label?.horizontal,
  );

  // Convert GOV.UK label classes to Tailwind equivalents
  let tailwindLabelClasses = $derived(
    clsx([
      "mb-1 block text-base leading-5 text-surface-dark-50 md:text-lg md:leading-6",
      labelClasses?.includes("govuk-label--s") && "font-semibold",
      labelClasses?.includes("govuk-label--m") &&
        "text-lg font-semibold leading-tight md:text-2xl",
      labelClasses?.includes("govuk-label--l") &&
        "text-2xl font-semibold leading-tight md:text-4xl",
      labelClasses?.includes("govuk-label--xl") &&
        "text-3xl font-semibold leading-tight md:text-5xl",
    ]),
  );

  function handleChange(event: Event) {
    if (!onchange) {
      return;
    }

    const target = event.target as HTMLSelectElement;
    const option = items.find(
      (item) => item.value === target.value || item.label === target.value,
    );
    onchange(option?.value);
  }
</script>

<div
  class={clsx([
    errorMessage && "mr-4 border-l-4 border-error pl-3",
    labelHorizontal && "flex items-center gap-4",
  ])}
>
  {#if labelText && !hideLabel}
    <label
      class={clsx([tailwindLabelClasses, labelHorizontal && "min-w-max"])}
      for={id}
    >
      {labelText}
    </label>
  {/if}

  {#if hint}
    <div
      id="{id}-hint"
      class="mb-4 text-base leading-5 text-surface-dark-25 md:text-lg md:leading-6"
    >
      {hint}
    </div>
  {/if}

  {#if errorMessage}
    <p
      id="{id}-error"
      class="mb-4 text-base font-bold leading-5 text-error md:text-lg md:leading-6"
    >
      <span class="sr-only">Error:</span>
      {errorMessage}
    </p>
  {/if}

  <select
    class={clsx([
      "h-9",
      "w-full",
      "rounded-xs",
      "border",
      "border-surface-light-50",
      "bg-white",
      "p-1",
      "text-surface-dark-50",
      "disabled:cursor-not-allowed",
      "disabled:bg-surface-light-95",
      "disabled:text-surface-dark-25",
      "disabled:opacity-50",
      errorMessage && "border-error",
      "focus-highlighted-outline",
    ])}
    {id}
    {name}
    value={typeof value === "string"
      ? value
      : items.find((item) => item.value === value)?.label}
    {disabled}
    {required}
    aria-describedby={[hint && `${id}-hint`, errorMessage && `${id}-error`]
      .filter(Boolean)
      .join(" ") || undefined}
    onchange={handleChange}
  >
    {#each items as item, i (i)}
      <option
        value={typeof item.value === "string" ? item.value : item.label}
        selected={value === item.value}
        class="bg-white text-surface-dark-50"
        data-testid={`${id}-option`}
      >
        {item.label}
      </option>
    {/each}
  </select>
</div>
