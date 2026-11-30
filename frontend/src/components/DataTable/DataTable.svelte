<script lang="ts" module>
  export type SortDirection = "asc" | "desc";

  export type SortState<T> = {
    key: keyof T & string;
    direction: SortDirection;
  };

  export type DataTableColumn<T> = {
    key: keyof T & string;
    label: string;
    sortable?: boolean;
    hidden?: boolean;
    columnSelect?: boolean;
    width?: string;
    align?: "left" | "center" | "right";
    sortValue?: (row: T) => unknown;
    filterValue?: (row: T) => string;
    displayValue?: (row: T) => string;
  };
</script>

<script lang="ts" generics="T extends Record<string, unknown>">
  import clsx from "clsx";

  import type { Snippet } from "svelte";

  import MaterialIcon from "../MaterialIcon.svelte";
  import ArrowForward from "../svg/material/ArrowForward.svelte";
  import SwapVert from "../svg/material/SwapVert.svelte";
  import Error from "../svg/material/Error.svelte";
  import LoadingIndicator from "../LoadingIndicator/LoadingIndicator.svelte";
  import TextInput from "../inputs/TextInput/TextInput.svelte";
  import Button from "../inputs/Button/Button.svelte";
  import Pagination from "../Pagination/Pagination.svelte";
  import SearchableSelect from "../inputs/SearchableSelect.svelte";

  type Props = {
    id?: string;
    rows?: T[];
    columns: DataTableColumn<T>[];
    caption?: string;
    sortable?: boolean;
    initialSort?: SortState<T>;
    searchable?: boolean;
    searchPlaceholder?: string;
    paginated?: boolean;
    pageSizes?: number[];
    columnSelect?: boolean;
    striped?: boolean;
    loadingCondition?: boolean;
    errorCondition?: boolean;
    emptyText?: string;
    errorText?: string;
    loadingText?: string;
    maxHeight?: string;
    onSortChange?: (sort: SortState<T> | null) => void;
    onRowClick?: (row: T) => void;
    cellContent?: Snippet<
      [content: unknown, row: T, column: DataTableColumn<T>]
    >;
  };

  let {
    id = "data-table",
    rows = [],
    columns,
    caption = "Data table",
    sortable = true,
    initialSort,
    searchable = true,
    searchPlaceholder,
    paginated = true,
    pageSizes = [10, 50, 100, 250, 500],
    columnSelect = true,
    striped = false,
    loadingCondition = false,
    errorCondition = false,
    emptyText = "No data available",
    errorText = "There was an error",
    loadingText = "Loading data...",
    maxHeight = "max-h-[50rem]",
    onSortChange,
    onRowClick,
    cellContent,
  }: Props = $props();

  let sort = $derived<SortState<T> | null>(initialSort ?? null);

  let announcement = $state("");

  let searchQuery = $state("");

  let pageSize = $derived(pageSizes[0]);

  const visibleColumns = $derived(columns.filter((column) => !column.hidden));

  const sortedRows = $derived.by(() => {
    if (!sort) {
      return rows;
    }

    const column = visibleColumns.find((column) => column.key === sort?.key);

    if (!column) {
      return rows;
    }

    return [...rows].sort((a, b) => {
      const aValue = getSortValue(a, column);
      const bValue = getSortValue(b, column);

      const result = compareValues(aValue, bValue);

      return sort?.direction === "asc" ? result : -result;
    });
  });

  const filteredRows = $derived.by(() => {
    const searchableColumns = visibleColumns.filter((column) => {
      return column.filterValue !== undefined || column.hidden !== true;
    });

    return sortedRows.filter((row) => {
      return searchableColumns.some((column) => {
        const value = column.filterValue?.(row) ?? row[column.key];
        return String(value ?? "")
          .toLocaleLowerCase()
          .includes(searchQuery.trim().toLocaleLowerCase());
      });
    });
  });

  const totalRows = $derived(filteredRows.length);
  const totalPages = $derived(
    paginated ? Math.max(1, Math.ceil(totalRows / pageSize)) : 1,
  );
  // Reading these here means any change to what is paged starts from the first page again.
  let currentPage = $derived.by(() => {
    void [rows, searchQuery, sort, pageSize];
    return 1;
  });
  const paginatedRows = $derived(
    paginated
      ? filteredRows.slice((currentPage - 1) * pageSize, currentPage * pageSize)
      : filteredRows,
  );

  function setPage(page: number) {
    currentPage = Math.min(Math.max(page, 1), totalPages);
    announcement = `Page ${currentPage} of ${totalPages}`;
  }

  function getSortValue(row: T, column: DataTableColumn<T>) {
    return column.sortValue ? column.sortValue(row) : row[column.key];
  }

  function compareValues(a: unknown, b: unknown): number {
    if (a === b) {
      return 0;
    }
    if (a == null) {
      return -1;
    }
    if (b == null) {
      return 1;
    }

    // Compare numbers
    if (typeof a === "number" && typeof b === "number") {
      return a - b;
    }

    // Compare dates
    if (a instanceof Date && b instanceof Date) {
      return a.getTime() - b.getTime();
    }

    // Compare strings
    return String(a).localeCompare(String(b), undefined, {
      numeric: true,
      sensitivity: "base",
    });
  }

  function isSortable(column: DataTableColumn<T>) {
    return sortable && column.sortable === true;
  }

  function isSortApplied(
    column: DataTableColumn<T>,
    sort: SortState<T> | null,
  ) {
    return sort && sort.key === column.key;
  }

  function sortBy(column: DataTableColumn<T>) {
    if (!isSortable(column)) {
      return;
    }

    if (!isSortApplied(column, sort)) {
      sort = {
        key: column.key,
        direction: "asc",
      };
    } else if (sort!.direction === "asc") {
      sort = {
        key: column.key,
        direction: "desc",
      };
    } else if (sort!.direction === "desc") {
      sort = null;
    }

    onSortChange?.(sort);

    announcement =
      `${column.label} sorted ` +
      `${sort?.direction === "asc" ? "ascending" : "descending"}`;
  }

  function getSortAriaLabel(column: DataTableColumn<T>) {
    if (!isSortable(column)) {
      return undefined;
    }

    if (!isSortApplied(column, sort)) {
      return `Sort by ${column.label}`;
    }

    return sort!.direction === "asc"
      ? `Sorted ascending by ${column.label}. Click to sort descending.`
      : `Sorted descending by ${column.label}. Click to sort ascending.`;
  }

  function getSortText(column: DataTableColumn<T>, sort: SortState<T> | null) {
    if (sort?.key !== column.key) {
      return "none";
    }
    if (sort.direction === "asc") {
      return "ascending";
    }
    return "descending";
  }
</script>

<div class="w-full">
  <div class="sr-only" aria-live="polite" aria-atomic="true">
    {announcement}
  </div>

  <div
    class={clsx([
      "flex",
      "justify-between",
      "items-center",
      "gap-2",
      "pb-4",
      "pt-2",
    ])}
  >
    {#if columnSelect}
      <SearchableSelect
        id={`${id}-visible-columns-select`}
        label="Visible columns"
        options={columns.map((column) => ({
          value: column.key,
          label: column.label,
        }))}
        hideLabel={true}
        placeholder={`${visibleColumns.length} columns visible`}
        selectedValues={visibleColumns.map((column) => column.key)}
        handleChange={(newVal) => {
          columns = columns.map((column) => ({
            ...column,
            hidden:
              newVal.value === column.key ? !column.hidden : column.hidden,
          }));
        }}
      />
    {/if}

    {#if searchable}
      <div class={clsx(["w-1/3", "ml-auto", "text-sm"])}>
        <TextInput
          id={`${id}-search-input`}
          label="Search"
          hideLabel={true}
          variant="search"
          value={searchQuery}
          setValue={(newValue) => (searchQuery = newValue)}
          placeholder={searchPlaceholder || "Search..."}
        />
      </div>
    {/if}
  </div>

  <div
    class={clsx([
      maxHeight,
      "overflow-x-auto",
      "rounded-lg",
      "border",
      "border-surface-light-80",
      "bg-white",
    ])}
  >
    <table class={clsx(["min-w-full", "divide-y", "divide-surface-light-80"])}>
      {#if caption}
        <caption class="sr-only">
          {caption}
        </caption>
      {/if}

      <thead class="bg-surface-light-95">
        <tr>
          {#each visibleColumns as column (column.key)}
            <th
              scope="col"
              class={clsx([
                "px-4",
                "py-3",
                "text-left",
                "text-xs",
                "font-[500]",
                "tracking-wide",
                "text-surface",
                column.align === "center" && "text-center",
                column.align === "right" && "text-right",
              ])}
              aria-sort={getSortText(column, sort)}
              data-testid={`header-${column.key}`}
            >
              {#if sortable && column.sortable !== false}
                <Button
                  variant="ghost"
                  justify="left"
                  size="xs"
                  ariaLabel={getSortAriaLabel(column)}
                  handleClick={() => sortBy(column)}
                  highlighted={sort?.key === column.key}
                  highlightVariant="none"
                >
                  <span>
                    {column.label}
                  </span>

                  <span aria-hidden="true" class="text-surface">
                    {#if sort?.key === column.key && sort.direction === "asc"}
                      <div class="rotate-90">
                        <MaterialIcon color="fill-surface">
                          <ArrowForward />
                        </MaterialIcon>
                      </div>
                    {:else if sort?.key === column.key && sort.direction === "desc"}
                      <div class="-rotate-90">
                        <MaterialIcon color="fill-surface">
                          <ArrowForward />
                        </MaterialIcon>
                      </div>
                    {:else}
                      <MaterialIcon color="fill-surface">
                        <SwapVert />
                      </MaterialIcon>
                    {/if}
                  </span>
                </Button>
              {:else}
                <span>{column.label}</span>
              {/if}
            </th>
          {/each}
        </tr>
      </thead>

      {#snippet messageRow(content: Snippet)}
        <tr>
          <td
            colspan={visibleColumns.length}
            class={clsx([
              "px-4",
              "py-12",
              "text-center",
              "text-sm",
              "text-surface",
            ])}
          >
            {@render content()}
          </td>
        </tr>
      {/snippet}

      {#snippet loadingMessage()}
        <div role="status">
          <LoadingIndicator size="3rem" />

          {loadingText}
        </div>
      {/snippet}

      {#snippet errorMessage()}
        <div
          role="alert"
          class="flex justify-center items-center flex-col gap-2"
        >
          <MaterialIcon size="3rem" color="fill-surface-light-50">
            <Error />
          </MaterialIcon>

          <p>{errorText}</p>
        </div>
      {/snippet}

      {#snippet noDataMessage()}
        <span>{emptyText}</span>
      {/snippet}

      <tbody class="divide-y divide-surface-light-80">
        {#if loadingCondition && !errorCondition}
          {@render messageRow(loadingMessage)}
        {:else if errorCondition}
          {@render messageRow(errorMessage)}
        {:else if paginatedRows.length === 0}
          {@render messageRow(noDataMessage)}
        {:else}
          {#each paginatedRows as row, i (i)}
            <tr
              class={clsx([
                "transition-colors",
                striped
                  ? "even:bg-surface-light-95 hover:bg-surface-light-95"
                  : "hover:bg-surface-light-95",
                Boolean(onRowClick) && "cursor-pointer",
              ])}
              onclick={() => onRowClick?.(row)}
              data-testid="datatable-row"
            >
              {#each visibleColumns as column (column.key)}
                {@const content = column.displayValue
                  ? column.displayValue(row)
                  : row[column.key]}

                <td
                  class={clsx([
                    "whitespace-nowrap",
                    "px-4",
                    "py-3",
                    "text-sm",
                    "text-surface-dark-25",
                    column.align === "center" && "text-center",
                    column.align === "right" && "text-right",
                  ])}
                  data-testid={`cell-${column.key}`}
                >
                  {#if cellContent}
                    {@render cellContent(content, row, column)}
                  {:else}
                    {#if typeof content === "string"}
                      {content}
                    {:else if typeof content === "function"}
                      {@render content()}
                    {/if}
                  {/if}
                </td>
              {/each}
            </tr>
          {/each}
        {/if}
      </tbody>
    </table>
  </div>
</div>

{#if paginated && !loadingCondition && !errorCondition}
  <div class="mt-4">
    <Pagination
      {id}
      totalItems={totalRows}
      {currentPage}
      {pageSize}
      {pageSizes}
      onPageChange={setPage}
      onPageSizeChange={(size) => (pageSize = size)}
    />
  </div>
{/if}
