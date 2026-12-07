# Pipeline after milestone 1

This is the design behind stage 1 of [ADR-0017](../decisions/0017-two-stage-pipeline-re-architecture.md), the
"Remove batch, S3 interactions and break down jobs" milestone of the Pipeline Re-architecture project in Linear
(target 2026-12-11). The ADR records the decision; this document describes what the pipeline should look like
once the milestone is complete. Parts of it are still in review or not yet started, so treat it as the target,
not a description of `main` today.

Stage 2 (replacing RQ with Temporal) and job visibility (milestone 3) are out of scope.

## What changes

| Before | After milestone 1 |
|---|---|
| Find themes and assign themes split across RQ, AWS Batch, S3, EventBridge and Lambda | Both run entirely as RQ jobs on the ECS worker |
| S3 is the hand-off between steps, and the source of truth while a job runs | The database is the only source of truth; jobs read and write PostgreSQL |
| One long job per consultation, questions processed one after another | One job per question, running concurrently |
| Slack notifications sent by a Lambda from Batch state-change events | Notifications sent directly from the worker jobs |
| One worker pool on one queue | Two worker groups, so short jobs always have a free worker |
| Worker count fixed (and reset on every deploy) | Worker scales on RQ queue depth |

The whole flow after milestone 1, from set up to analysis. Each coordinator runs on `default`; each per-question
job runs on `pipeline`. Every job reads from and writes to PostgreSQL, and nothing goes through S3.

```mermaid
flowchart TD
    U1(["User uploads consultation"]) --> IMP["import_consultation<br/>(default)"]
    IMP -->|"responses, embeddings"| DB[(PostgreSQL)]
    IMP --> SETUP["stage: SETUP"]

    SETUP --> U2(["User starts find themes"])
    U2 -->|"stage → FINDING_THEMES"| FTC["process_find_themes<br/>coordinator (default)"]
    FTC -->|"Slack: RUNNING"| SL[Slack]
    FTC -->|"create, total = N questions"| RT1[("run tracker<br/>(Redis)")]
    FTC --> FQ1["find themes: question 1<br/>(pipeline)"]
    FTC --> FQ2["find themes: question 2<br/>(pipeline)"]
    FTC --> FQN["find themes: question N<br/>(pipeline)"]
    FQ1 & FQ2 & FQN -->|"candidate themes"| DB
    FQ1 & FQ2 & FQN -->|"done / failed"| RT1
    RT1 -->|"last job out"| FTF["finalise find themes"]
    FTF -->|"Slack: SUCCEEDED / FAILED"| SL
    FTF --> FIN["stage: FINALISING_THEMES"]

    FIN --> U3(["User reviews and selects themes"])
    U3 -->|"selected themes"| DB
    U3 --> U4(["User starts assign themes"])
    U4 -->|"stage → ASSIGNING_THEMES"| ATC["assign themes<br/>coordinator (default)"]
    ATC -->|"Slack: RUNNING"| SL
    ATC -->|"create, total = N questions"| RT2[("run tracker<br/>(Redis)")]
    ATC --> AQ1["assign themes: question 1<br/>(pipeline)"]
    ATC --> AQ2["assign themes: question 2<br/>(pipeline)"]
    ATC --> AQN["assign themes: question N<br/>(pipeline)"]
    AQ1 & AQ2 & AQN -->|"response annotations"| DB
    AQ1 & AQ2 & AQN -->|"done / failed"| RT2
    RT2 -->|"last job out"| ATF["finalise assign themes"]
    ATF -->|"Slack: SUCCEEDED / FAILED"| SL
    ATF --> AN["stage: ANALYSIS"]
```

- **Coordinators** are short: they check the stage, pick the questions to process, create the run tracker and
  enqueue one job per question. They hold a `default` worker for seconds, not hours.
- **Per-question jobs** do the LLM work. They run concurrently, as many at once as there are pipeline workers,
  and each writes its own results to the database when it finishes.
- **The run tracker** counts finished questions. Only the job that finishes last runs the finalise step, so
  the run ends exactly once whatever order the questions finish in.
- **Finalise** moves the stage on and sends the Slack notification. If every question failed, it returns
  the consultation to the previous stage instead and sends FAILED.

## Queues and workers

Long-running per-question jobs go on a dedicated `pipeline` queue. Everything else (imports, exports, clones,
deletes, and the coordinator jobs below) stays on `default`.

```mermaid
flowchart LR
    subgraph queues["Redis (RQ)"]
        D[default queue]
        P[pipeline queue]
    end
    G["general worker group<br/>listens: default"]
    PW["pipeline worker group<br/>listens: default, pipeline<br/>autoscaled on queue depth"]
    D --> G
    D --> PW
    P --> PW
```

- Without the split, a consultation with ten questions could take every worker for hours, and short jobs would
  queue behind it. The general group never takes `pipeline` work, so there is always a route for short jobs.
- Pipeline workers also take `default` work when they are idle, so no capacity is wasted.
- Both groups share the backend image; `RQ_QUEUES` picks the queues, and each group reports its own
  `OTEL_SERVICE_NAME` (`consult-worker-general`, `consult-worker-pipeline`).
- Autoscaling (PRO-1049) scales out when waiting jobs exceed running tasks, and uses ECS task scale-in
  protection so a running job is never killed by scale-in.

## Find themes

```mermaid
flowchart TD
    API["API: start find themes<br/>stage SETUP → FINDING_THEMES"] -->|enqueue on default| C["process_find_themes<br/>(coordinator)"]
    C -->|"RunTracker.create(total = N)"| R[("Redis run tracker")]
    C -->|enqueue N jobs on pipeline| Q1[question job 1]
    C --> Q2[question job 2]
    C --> QN[question job N]
    Q1 & Q2 & QN -->|candidate themes| DB[(PostgreSQL)]
    Q1 & Q2 & QN -->|"mark done (and failed, if it failed)"| R
    R -->|only the last job out| F[finalise_find_themes]
    F -->|"stage → FINALISING_THEMES"| DB
    F --> M["map candidate themes<br/>to responses"]
    F --> S[Slack]
```

1. The API moves the consultation to `FINDING_THEMES` and enqueues the coordinator on `default`.
2. The coordinator checks the stage, sends a RUNNING notification, picks the open questions that have
   responses, and creates a run tracker for that many jobs. The tracker carries the run's fixed facts
   (consultation, run id, user, model) so every job sees the same values.
3. One question job per question runs on `pipeline`. Each one finds themes for its own question and writes
   them to the database.
4. Each job reports to the run tracker when it finishes, whether it succeeded or failed. The tracker is an
   atomic Redis counter, so exactly one job (the last to finish) sees the run complete, even if several finish
   at the same moment.
5. That last job runs the finalise step: it moves the stage to `FINALISING_THEMES`, starts candidate-theme
   mapping and sends SUCCEEDED.

A consultation with no eligible questions skips straight to finalise.

rq's own options don't fit step 4: a dependent job with `allow_failure=True` is deferred forever if a
dependency has already failed when it is enqueued (rq 2.6.1), and a waiting "finaliser" job would hold a
worker idle for the whole run.

### When a question fails

```mermaid
flowchart TD
    start[question job runs] --> work[find themes for one question]
    work -->|succeeded| done[mark done]
    work -->|raised| failed["mark done and failed<br/>(one transaction)"]
    killed["timed out or worker lost"] -->|"rq on_failure"| failed
    done --> last{last of N?}
    failed --> last
    last -->|no| finish[end]
    last -->|yes| all{every question failed?}
    all -->|yes| reset["stage → SETUP<br/>Slack FAILED"]
    all -->|no| fin["finalise with the questions that succeeded<br/>log the skipped ones"]
```

- One failed question doesn't sink the run: it is logged and left out, and the rest carry on.
- A failure is recorded in the same Redis transaction as the "done" count, so the finalise step always sees
  every failure.
- If every question failed, the consultation goes back to `SETUP` so the user can retry.
- If the coordinator itself fails, the consultation goes back to `SETUP` and FAILED is sent.

## Assign themes

Assign themes (PRO-1037) follows the same pattern: a coordinator on `default`, one job per question on
`pipeline`, the same run tracker, and a finalise step run by the last job out, which moves the consultation
to `ANALYSIS`. Each question job writes its response annotations to the database directly, so there is no
import step.

```mermaid
flowchart TD
    API["API: start assign themes<br/>stage → ASSIGNING_THEMES"] -->|enqueue on default| C[coordinator]
    C -->|"RunTracker.create(total = N)"| R[("Redis run tracker")]
    C -->|enqueue N jobs on pipeline| Q[question jobs]
    Q -->|response annotations| DB[(PostgreSQL)]
    Q -->|mark done / failed| R
    R -->|last job out| F[finalise]
    F -->|"stage → ANALYSIS"| DB
    F --> S[Slack]
```

## Consultation stages

The stages don't change: `SETUP → FINDING_THEMES → FINALISING_THEMES → ASSIGNING_THEMES → ANALYSIS`. Stage moves
in the finalise step use a conditional update, so two finalise calls for the same run can't both move the stage
or start mapping twice.

## Known limitations after milestone 1

These are accepted for milestone 1 because RQ has no durable execution; Temporal (milestone 2) is meant to
remove most of them.

- **A worker killed outright** (for example by a deploy mid-run) is only noticed by rq after the job's timeout,
  so the consultation can sit in `FINDING_THEMES` for up to a day. An admin action, "Reset find themes to
  setup", recovers it. Scale-in protection (PRO-1049) removes scale-in as a cause, but not deploys.
- **A reset then restart** can be completed by jobs still running from the old run, because runs aren't tied
  to an "active run" on the consultation.
- **Losing the Redis keys mid-run** stalls the run until an admin reset; the run tracker logs an error when
  it happens.
- **A failed finalise step** resets the consultation to `SETUP`, the same as today. The themes are kept, but
  recovery is manual.
- **Fewer runs in parallel across consultations**: pipeline workers take question jobs first come, first served,
  so one large consultation can delay another's questions until autoscaling catches up. There is no
  per-consultation cap.
- **Retries are manual**: a failed question is left out rather than retried.

## Open questions

- Question-job timeout: currently a day, to be shortened once real per-question durations are known.
- Worker sizing, autoscaling limits and cooldowns: set from the load test (PRO-1038, PRO-1039).
- Whether candidate-theme mapping after find themes runs as its own per-question run on `pipeline`, or inside
  each find-themes question job.
