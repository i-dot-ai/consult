"""Shared context and last-job detection for a fan-out run.

The run's fixed facts (which consultation, which S3 prefix, ...) are set once as
``context`` and travel to every job inside the tracker, so jobs can't disagree about
them. Only the finished-job counters live in Redis, because those must be shared.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

from django.conf import settings
from django_rq import get_connection

logger = settings.LOGGER

# Must outlive the longest run, but expire after 1 week so that abandoned runs don't leak keys.
TTL_SECONDS = 7 * 24 * 3600


@dataclass(frozen=True)
class RunContext:
    """Facts fixed for a whole run, so no job can see different values."""

    consultation_id: UUID
    run_date: str  # S3 output prefix; unique per run so retries can't import stale files
    user_id: int
    model_name: str


class RunTracker:
    """A run's context plus its finished-job count in Redis.

    Picklable so rq can hand the same tracker to every job; the Redis connection is
    fetched on use rather than stored for that reason.
    """

    def __init__(self, run_id: str, context: RunContext):
        self.run_id = run_id
        self.context = context
        self._total_key = f"run_tracker:{run_id}:total"
        self._done_key = f"run_tracker:{run_id}:done"
        self._failed_key = f"run_tracker:{run_id}:failed"

    def __repr__(self) -> str:
        return f"RunTracker({self.run_id})"

    @property
    def connection(self):
        return get_connection("default")

    @classmethod
    def create(cls, total: int, context: RunContext) -> "RunTracker":
        """Start a run of ``total`` jobs that all share ``context``."""
        tracker = cls(uuid4().hex, context)
        tracker.connection.set(tracker._total_key, total, ex=TTL_SECONDS)
        logger.info(
            "Started run {run_id} of {total} jobs for consultation {consultation_id}",
            run_id=tracker.run_id,
            total=total,
            consultation_id=str(context.consultation_id),
        )
        return tracker

    def mark_done(self, item: str, failed: bool = False) -> bool:
        """Record an item as finished; True only for the call that completes the run.

        Add and count happen in one MULTI/EXEC, so two jobs finishing together cannot
        both see the full count. Re-marking an item (e.g. `finally` plus `on_failure`)
        is a no-op. A failure is recorded in the same transaction, so whoever completes
        the run always sees every failure.
        """
        pipe = self.connection.pipeline(transaction=True)
        if failed:
            pipe.sadd(self._failed_key, item)
            pipe.expire(self._failed_key, TTL_SECONDS)
        pipe.sadd(self._done_key, item)
        pipe.expire(self._done_key, TTL_SECONDS)
        pipe.scard(self._done_key)
        pipe.get(self._total_key)
        added, _, done_count, total = pipe.execute()[-4:]
        if total is None:
            # Expired or lost from Redis: no job can ever complete this run.
            logger.error(
                "Run {run_id} has no total in Redis, so it cannot complete",
                run_id=self.run_id,
                item=item,
            )
            return False
        if not added:
            logger.info(
                "Run {run_id} item {item} already marked done", run_id=self.run_id, item=item
            )
            return False
        logger.info(
            "Run {run_id} item {item} {outcome} ({done_count}/{total})",
            run_id=self.run_id,
            item=item,
            outcome="failed" if failed else "done",
            done_count=done_count,
            total=int(total),
        )
        return done_count == int(total)

    def failed_items(self) -> list[str]:
        """The items marked failed so far, sorted so logs are stable."""
        return sorted(item.decode() for item in self.connection.smembers(self._failed_key))

    def all_failed(self) -> bool:
        """True if every item of the run failed, so there is nothing worth completing."""
        pipe = self.connection.pipeline(transaction=True)
        pipe.scard(self._failed_key)
        pipe.get(self._total_key)
        failed_count, total = pipe.execute()
        return total is not None and int(total) > 0 and failed_count == int(total)

    def report_done(self, item: str, on_last: Callable[[], None], failed: bool = False) -> None:
        """Mark an item finished and run ``on_last`` if it was the final one.

        ``on_last`` gets one chance: if it raises, no later report can complete the run, so it
        must leave the run in a state users can recover from (see ADR-0017, negative consequence 6).
        """
        if self.mark_done(item, failed=failed):
            logger.info("Run {run_id} complete; {item} was last", run_id=self.run_id, item=item)
            on_last()

    @contextmanager
    def reporting(self, item: str, on_last: Callable[[], None]) -> Iterator[None]:
        """Report ``item`` done however the block ends, and failed unless it finished normally.

        Errors are not swallowed here: whether one failure is fatal is the caller's policy,
        so let them leave the block or the item counts as a success.
        A process killed outright never gets here; pair with rq's ``on_failure`` for that.
        """
        failed = True
        try:
            yield
            failed = False
        finally:
            self.report_done(item, on_last, failed=failed)

    def clear(self) -> None:
        """Drop the run's keys once it has finished, rather than waiting for the TTL."""
        self.connection.delete(self._total_key, self._done_key, self._failed_key)
