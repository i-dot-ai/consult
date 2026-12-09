from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4

import pytest
from rq.serializers import DefaultSerializer

from data_pipeline.run_tracker import TTL_SECONDS, RunContext, RunTracker


def make_context() -> RunContext:
    return RunContext(
        consultation_id=uuid4(),
        run_date="2026-12-03_12-00-00-000000",
        user_id=1,
        model_name="gpt-4.1",
    )


@pytest.fixture
def run(request):
    """One run of three jobs; parametrise indirectly for a different number of jobs."""
    run = RunTracker.create(getattr(request, "param", 3), make_context())
    yield run
    run.clear()


def test_only_the_last_job_completes_the_run(run):
    assert [run.mark_done(job) for job in "abc"] == [False, False, True]


def test_a_job_reporting_twice_never_fires_again(run):
    assert [run.mark_done(job) for job in "aabbcc"] == [False, False, False, False, True, False]


@pytest.mark.parametrize("run", [50], indirect=True)
def test_concurrent_finishers_complete_the_run_exactly_once(run):
    jobs = [str(i) for i in range(50)]
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(run.mark_done, jobs))
    assert results.count(True) == 1


def test_unknown_run_never_completes_and_not_all_failed():
    unknown = RunTracker("no-such-run", make_context())
    assert not unknown.mark_done("a")
    assert not unknown.all_failed()
    unknown.clear()  # mark_done still recorded the item


def test_each_job_gets_its_own_pickled_copy_but_they_share_the_counters(run):
    """rq pickles job arguments, so every job holds a copy of the same run."""
    copy_for_job_a = DefaultSerializer.loads(DefaultSerializer.dumps(run))
    copy_for_job_b = DefaultSerializer.loads(DefaultSerializer.dumps(run))

    assert copy_for_job_a.context == run.context
    assert not copy_for_job_a.mark_done("a")
    assert not copy_for_job_b.mark_done("b")
    assert run.mark_done("c")


def test_keys_expire(run):
    run.mark_done("a", failed=True)
    for key in (run._total_key, run._done_key, run._failed_key):
        # Close to the full TTL, so a missing or far-too-short expiry both fail.
        assert TTL_SECONDS - 60 < run.connection.ttl(key) <= TTL_SECONDS


def test_failed_jobs_are_listed_once_and_sorted(run):
    assert run.failed_items() == []
    for job in ("b", "a", "b"):
        run.mark_done(job, failed=True)
    assert run.failed_items() == ["a", "b"]


def test_all_failed_only_when_every_job_has_failed(run):
    for job in "aabc":
        assert not run.all_failed()
        run.mark_done(job, failed=True)  # repeats don't count twice
    assert run.all_failed()


def test_reporting_runs_on_last_only_for_the_final_job(run):
    calls = []
    for job in "abc":
        with run.reporting(job, lambda: calls.append("final")):
            assert calls == []
    assert calls == ["final"]
    assert run.failed_items() == []


@pytest.mark.parametrize("error", [RuntimeError, SystemExit])  # SystemExit: warm shutdown
def test_reporting_marks_a_raising_block_failed_before_on_last_runs(run, error):
    seen_by_on_last = []
    run.mark_done("a")
    run.mark_done("b")
    with (
        pytest.raises(error),
        run.reporting("c", lambda: seen_by_on_last.extend(run.failed_items())),
    ):
        raise error()
    assert seen_by_on_last == ["c"]


def test_reporting_then_report_done_for_the_same_job_fires_once(run):
    run.mark_done("a")
    run.mark_done("b")
    on_last = Mock()
    with run.reporting("c", on_last):
        pass
    on_last.assert_called_once()

    unexpected = Mock()
    run.report_done("c", unexpected)  # e.g. on_failure after the finally
    unexpected.assert_not_called()


def test_clear_removes_the_run(run):
    run.mark_done("a", failed=True)
    run.clear()
    assert run.connection.exists(run._total_key, run._done_key, run._failed_key) == 0
