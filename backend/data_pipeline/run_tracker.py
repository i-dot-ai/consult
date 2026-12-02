"""Shared context and last-job detection for a fan-out run.

The run's fixed facts (which consultation, which S3 prefix, ...) are set once as
``context`` and travel to every job inside the tracker, so jobs can't disagree about
them. Only the finished-job counters live in Redis, because those must be shared.

This should be moved to ADR:
rq's Dependency can't detect the last job: a dependent enqueued after one of its
dependencies has already failed stays deferred forever, even with allow_failure=True.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

from django_rq import get_connection

# Must outlive the longest run, but expire so abandoned runs don't leak keys.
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
        return tracker

    def mark_done(self, item: str) -> bool:
        """Record an item as finished; True only for the call that completes the run.

        Add and count happen in one MULTI/EXEC, so two jobs finishing together cannot
        both see the full count. Re-marking an item (e.g. `finally` plus `on_failure`)
        is a no-op.
        """
        pipe = self.connection.pipeline(transaction=True)
        pipe.sadd(self._done_key, item)
        pipe.expire(self._done_key, TTL_SECONDS)
        pipe.scard(self._done_key)
        pipe.get(self._total_key)
        added, _, done_count, total = pipe.execute()
        return bool(added) and total is not None and done_count == int(total)

    def mark_failed(self, item: str) -> None:
        """Record that an item produced nothing; separate from done so the run still ends."""
        pipe = self.connection.pipeline(transaction=True)
        pipe.sadd(self._failed_key, item)
        pipe.expire(self._failed_key, TTL_SECONDS)
        pipe.execute()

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

    def report_done(self, item: str, on_last: Callable[[], None]) -> None:
        """Mark an item finished and run ``on_last`` if it was the final one."""
        if self.mark_done(item):
            on_last()

    @contextmanager
    def reporting(self, item: str, on_last: Callable[[], None]) -> Iterator[None]:
        """Report ``item`` done however the block ends, so a failure can't stall the run.

        Errors are not swallowed here: whether one failure is fatal is the caller's policy.
        A process killed outright never gets here; pair with rq's ``on_failure`` for that.
        """
        try:
            yield
        finally:
            self.report_done(item, on_last)

    def clear(self) -> None:
        """Drop the run's keys once it has finished, rather than waiting for the TTL."""
        self.connection.delete(self._total_key, self._done_key, self._failed_key)
