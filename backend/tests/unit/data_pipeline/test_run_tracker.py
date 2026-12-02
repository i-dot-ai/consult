import pickle
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from data_pipeline.run_tracker import TTL_SECONDS, RunContext, RunTracker


def make_context(**overrides) -> RunContext:
    fields = {
        "consultation_id": uuid4(),
        "run_date": "2026-12-03_12-00-00-000000",
        "user_id": 1,
        "model_name": "gpt-4.1",
    }
    return RunContext(**{**fields, **overrides})


@pytest.fixture
def create_run():
    """Create runs and remove their keys afterwards, so tests leave Redis clean."""
    created: list[RunTracker] = []

    def create(total: int, context: RunContext | None = None) -> RunTracker:
        created.append(RunTracker.create(total, context or make_context()))
        return created[-1]

    yield create
    for run in created:
        run.clear()


def test_only_the_last_item_completes_the_run(create_run):
    run = create_run(3)
    assert [run.mark_done(item) for item in "abc"] == [False, False, True]


def test_remarking_an_item_never_fires_again(create_run):
    run = create_run(2)
    run.mark_done("a")
    assert run.mark_done("a") is False
    assert run.mark_done("b") is True
    assert run.mark_done("b") is False


def test_concurrent_finishers_complete_the_run_exactly_once(create_run):
    items = [str(i) for i in range(50)]
    run = create_run(len(items))
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(run.mark_done, items))
    assert results.count(True) == 1


def test_unknown_run_never_completes():
    assert RunTracker("no-such-run", make_context()).mark_done("a") is False


def test_a_pickled_tracker_carries_its_context_and_shares_the_counters(create_run):
    """rq pickles job arguments, so each job gets a copy that must still count together."""
    context = make_context(user_id=7)
    run = create_run(2, context)

    copy_for_job_a = pickle.loads(pickle.dumps(run))
    copy_for_job_b = pickle.loads(pickle.dumps(run))

    assert copy_for_job_a.context == context
    assert copy_for_job_a.mark_done("a") is False
    assert copy_for_job_b.mark_done("b") is True


def test_context_cannot_be_changed(create_run):
    run = create_run(1)
    with pytest.raises(AttributeError):
        run.context.run_date = "other"


def test_runs_do_not_share_counters(create_run):
    first, second = create_run(1), create_run(1)

    assert first.run_id != second.run_id
    assert first.mark_done("a") is True
    assert second.mark_done("a") is True


def test_keys_expire(create_run):
    run = create_run(1)
    run.mark_done("a")
    for key in (run._total_key, run._done_key):
        assert 0 < run.connection.ttl(key) <= TTL_SECONDS


def test_all_failed_only_when_every_item_has_failed(create_run):
    run = create_run(2)
    assert run.all_failed() is False
    run.mark_failed("a")
    assert run.all_failed() is False
    run.mark_failed("a")  # repeats don't count twice
    assert run.all_failed() is False
    run.mark_failed("b")
    assert run.all_failed() is True


def test_failed_items_lists_each_failed_item_once_sorted(create_run):
    run = create_run(3)
    assert run.failed_items() == []
    for item in ("b", "a", "b"):
        run.mark_failed(item)
    assert run.failed_items() == ["a", "b"]


def test_all_failed_is_false_for_an_unknown_run():
    assert RunTracker("no-such-run", make_context()).all_failed() is False


def test_reporting_runs_on_last_only_for_the_final_item(create_run):
    calls = []
    run = create_run(2)
    with run.reporting("a", lambda: calls.append("final")):
        pass
    assert calls == []
    with run.reporting("b", lambda: calls.append("final")):
        pass
    assert calls == ["final"]


def test_reporting_still_reports_when_the_block_raises(create_run):
    calls = []
    run = create_run(1)
    with pytest.raises(RuntimeError), run.reporting("a", lambda: calls.append("final")):
        raise RuntimeError("boom")
    assert calls == ["final"]


def test_reporting_then_report_done_for_the_same_item_fires_once(create_run):
    calls = []
    run = create_run(1)
    with run.reporting("a", lambda: calls.append("final")):
        pass
    run.report_done("a", lambda: calls.append("final"))  # e.g. on_failure after the finally
    assert calls == ["final"]


def test_clear_removes_the_run(create_run):
    run = create_run(1)
    run.mark_done("a")
    run.clear()
    assert run.connection.exists(run._total_key, run._done_key) == 0
