<script lang="ts">
  import Title from "../../../Title.svelte";
  import Panel from "../../../dashboard/Panel/Panel.svelte";
  import Button from "../../../inputs/Button/Button.svelte";
  import Alert from "../../../Alert/Alert.svelte";
  import FileInput from "../../../inputs/FileInput/FileInput.svelte";
  import StepTitle from "../../../surveyImport/StepTitle/StepTitle.svelte";
  import LoadingIndicator from "../../../LoadingIndicator/LoadingIndicator.svelte";
  import MaterialIcon from "../../../MaterialIcon.svelte";
  import Check from "../../../svg/material/Check.svelte";
  import CheckCircle from "../../../svg/material/CheckCircle.svelte";
  import Upload from "../../../svg/material/Upload.svelte";
  import Warning from "../../../svg/material/Warning.svelte";

  import {
    buildConsultationDeepValidationQuery,
    buildConsultationUploadQuery,
  } from "../../../../global/queries/consultations/queries";
  import {
    getConsultationViewUrl,
    getDataUploadChecksUrl,
  } from "../../../../global/routes";

  interface Props {
    consultationId: string;
  }

  let { consultationId }: Props = $props();

  let deepValidation = $derived(
    buildConsultationDeepValidationQuery(consultationId, async () => {
      showDeepValidationError = true;
    }),
  );

  let upload = $derived(
    buildConsultationUploadQuery(consultationId, async () => {
      showUploadError = true;
    }),
  );

  // There's a moment between query succeeding and redirect occuring
  // including isSuccess therefore prevents user from clicking inbetween the two
  let finalUploadInProgress = $derived(
    upload.query.isPending || upload.query.isSuccess,
  );

  let fileUploadedForValidation = $derived(deepValidation.query.data);

  const MB_500 = 524288000;

  let fileChosen: null | File = $state(null);
  let showDeepValidationError = $state(false);
  let showUploadError = $state(false);

  function resetFileChosen() {
    fileUploadedForValidation = null;
    fileChosen = null;
    showDeepValidationError = false;
  }
</script>

<section>
  <StepTitle stepNo={3} title="Upload your file" Icon={Upload} />

  <p class="text-neutral-500 mt-4 mb-6">
    Provided data is in the correct format, Consult uploads it into the app.
  </p>
</section>

<section>
  <Panel>
    {#if !fileUploadedForValidation}
      {#if deepValidation.query.isPending}
        <div class="my-4">
          <LoadingIndicator size="3rem" />
          <p class="text-center text-neutral-500 text-sm">
            Checking your file...
          </p>
        </div>
      {:else}
        {#if showDeepValidationError}
          <div class="mb-4">
            <Alert variant="error">
              File could not be uploaded for validation.
            </Alert>
          </div>
        {/if}

        <FileInput
          id="file-upload"
          title="Drop your file here"
          subtitle=".xlsx or .csv, up to 500MB"
          accept=".csv, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          multiple={false}
          maxSize={MB_500}
          confirmHint="Checking sends the file to Consult. Nothing is added to the consultation yet."
          confirmButtonText="Check the file"
          onConfirm={async (files: File[]) => {
            // reset error displayed if any
            showDeepValidationError = false;

            // There should only be 1 file selected as multiple is set to false
            // but in case there are more, use only the first one
            const file = files[0];
            fileChosen = file;

            const formData = new FormData();
            formData.append("file", file);

            try {
              await deepValidation.fetch({ body: formData });
            } catch (e) {
              console.error(e);
            }
          }}
        />
      {/if}
    {:else}
      {#if !deepValidation.query.data?.valid}
        <div class="p-2">
          <div class="flex items-center gap-2">
            <MaterialIcon color="fill-red-800" size="1.5rem">
              <Warning />
            </MaterialIcon>
            <Title level={2}>
              <span class="text-md">This file is not valid</span>
            </Title>
          </div>

          <div>
            <p class="text-neutral-500 text-md my-4">
              The file {(fileChosen! as File).name} does not meet the requirements.
            </p>

            {#if deepValidation.query.data?.errors}
              <div
                class="border border-2 border-red-500 p-4 rounded-lg mt-4 mb-8"
              >
                <p class="text-sm text-red-500 mb-4">There is a problem</p>

                <ul class="list-disc">
                  {#each deepValidation.query.data?.errors as error, i (i)}
                    <li class="text-red-500 text-sm ml-8">
                      {#if error.cell}
                        <span>Cell {error.cell}:</span>
                      {/if}

                      {error.message}
                    </li>
                  {/each}
                </ul>
              </div>
            {/if}
          </div>

          <div>
            <Button
              variant="primary"
              size="sm"
              handleClick={resetFileChosen}
              title="Select another file to validate"
            >
              Choose a different file
            </Button>
            <Button
              variant="outline"
              size="sm"
              href={getDataUploadChecksUrl(consultationId)}
              title="Go back to the upload checklist"
            >
              Back to the checklist
            </Button>
          </div>
        </div>
      {:else}
        {@const fileName = (fileChosen! as File).name}

        {#if showUploadError}
          <div class="mb-4">
            <Alert variant="error">File could not be uploaded.</Alert>
          </div>
        {/if}

        <div class="p-2">
          <div class="flex items-center gap-2">
            <MaterialIcon color="fill-secondary" size="1.5rem">
              <CheckCircle />
            </MaterialIcon>
            <Title level={2}>
              <span class="text-md">{fileName} passed the checks</span>
            </Title>
          </div>

          <p class="text-neutral-500 text-md my-4">
            The file can be read and is laid out for Consult.
          </p>

          <div class="flex gap-2 items-center my-8">
            <MaterialIcon color="fill-secondary" size="1.5rem">
              <Check />
            </MaterialIcon>

            <p>The file opens and every row can be read</p>
          </div>

          <div class="flex gap-12 items-center border-t border-b py-4">
            {#snippet infoItem(number: number | null | undefined, text: string)}
              <p class="flex flex-col">
                <span class="text-2xl font-[500]">
                  {#if number === null || number === undefined}
                    Uncalculated
                  {:else}
                    {number || 0}
                  {/if}
                </span>
                <span class="text-sm text-neutral-500">{text}</span>
              </p>
            {/snippet}

            {@render infoItem(
              deepValidation.query.data?.question_count,
              "questions found",
            )}
            {@render infoItem(
              deepValidation.query.data?.response_count,
              "responses found",
            )}
            {@render infoItem(
              deepValidation.query.data?.blank_cell_count,
              "cells left blank",
            )}
          </div>

          <div>
            <p class="text-neutral-800 my-4">
              Uploading adds the responses to Consult. This can take a few
              hours. You can leave once the file is uploaded. The consultation
              page shows when the responses are added.
            </p>

            <p class="text-neutral-500">
              One file per consultation. It cannot be replaced after it is
              uploaded.
            </p>

            <div class="my-4">
              <Button
                variant="text"
                noPadding={true}
                handleClick={resetFileChosen}
              >
                Choose a different file
              </Button>
            </div>
          </div>

          <Panel bg={true} border={true}>
            <p class="text-neutral-500">
              The content of the responses has not been read. Whether personal
              information has been removed, and whether the wording is right, is
              still yours to confirm. You'll see every question once the
              responses are added.
            </p>
          </Panel>
        </div>
      {/if}
    {/if}
  </Panel>
</section>

<section>
  <div class="flex justify-between mt-8">
    <Button
      variant="default"
      size="sm"
      href={getDataUploadChecksUrl(consultationId)}
      title="Back to checklist"
    >
      Back
    </Button>
    {#if deepValidation.query.data?.valid}
      <Button
        variant="primary"
        size="sm"
        title="Upload your chosen file"
        disabled={finalUploadInProgress}
        handleClick={async () => {
          // reset upload error alert
          showUploadError = false;

          // there must be a file chosen
          if (!fileChosen) {
            return;
          }

          const formData = new FormData();
          formData.append("file", fileChosen);

          try {
            await upload.fetch({ body: formData });
          } catch (e) {
            console.error(e);
            return;
          }

          // redirect when upload is done
          window.location.href = getConsultationViewUrl(consultationId);
        }}
      >
        {#if finalUploadInProgress}
          <LoadingIndicator size="1rem" /> Uploading...
        {:else}
          Upload Responses
        {/if}
      </Button>
    {/if}
  </div>
</section>
