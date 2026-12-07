<script lang="ts">
  import clsx from "clsx";

  import Title from "../../Title.svelte";
  import Button from "../../inputs/Button/Button.svelte";
  import { parseEmails } from "./parseEmails";
  import { Routes } from "../../../global/routes";

  let emailsInput: string = "";
  let isStaff: boolean = false;
  let loading: boolean = false;

  type MultipleUserError = { email: string; error: string }[];
  let error: MultipleUserError | string | undefined;

  const handleSubmit = async () => {
    loading = true;

    const emails = parseEmails(emailsInput);

    if (emails.length === 0) {
      error = "Please enter at least one email address.";
      loading = false;
      return;
    }

    try {
      const reqBody = emails.length === 1 ? { email: emails[0] } : { emails };
      const res = await fetch(Routes.ApiUsers, {
        method: "POST",
        body: JSON.stringify({
          ...reqBody,
          is_staff: isStaff,
        }),
        headers: { "Content-Type": "application/json" },
      });

      if (res.ok) {
        window.location.href = Routes.SupportUsers;
      } else {
        if (emails.length === 1) {
          const errorResponse: { email?: string[] } = await res.json();
          error = errorResponse.email?.[0] || "something went wrong.";
          return;
        } else {
          const errorResponse: {
            errors: { email: string; errors: { email?: string[] } }[];
          } = await res.json();
          error = errorResponse.errors.map(({ email, errors }) => ({
            email,
            error: errors.email?.[0] || "something went wrong.",
          }));
        }
      }
    } catch (err: unknown) {
      error = err instanceof Error ? err.message : "something went wrong.";
    } finally {
      loading = false;
    }
  };
</script>

<Title level={1} text="Add a user" />
<form
  class={clsx(["max-w-md", "mt-4", "flex", "flex-col", "gap-4"])}
  on:submit|preventDefault={handleSubmit}
>
  <label for="emailsInput">Email addresses</label>
  <textarea
    id="emailsInput"
    rows="3"
    class="rounded-sm border border-surface-light-50 px-3 py-2 focus-highlighted-outline"
    placeholder="Enter one or more email addresses, separated by comma, space, or newline."
    bind:value={emailsInput}
    disabled={loading}></textarea>
  {#if error}
    {#if typeof error === "string"}
      <p class="text-sm text-error">{`Error: ${error}`}</p>
    {:else}
      {#each error as err, i (i)}
        <p class="text-sm text-error">
          {`Error for ${err.email}: ${err.error}`}
        </p>
      {/each}
    {/if}
  {/if}

  <div class="flex">
    <Button variant="primary" disabled={loading}>Add user</Button>
  </div>

  <div class="mt-4">
    <a
      href={Routes.SupportUsers}
      class="text-surface-dark-25 underline focus-highlighted"
    >
      ← Back to users
    </a>
  </div>
</form>
