"""SCHEDULE-NEXT-RUN-1: the scheduled-job listing reports each job's next fire time.

`create_nodus_scheduled_job` returned `next_run_at` computed from the cron; the listing
(`GET /platform/nodus/schedule`) serialised its rows with no `next_run_at`, so every job read
`None` there, including one that fired every minute (seen live 2026-12-27). Now the listing
computes it per row the same way.

Under pytest `import apscheduler` resolves to the vendored stub, whose CronTrigger cannot compute
fire times. So `_parse_cron` is replaced with a controllable trigger here, as in
`test_nodus_schedule_misfire.py`. The real cron math is APScheduler's. What is under test is that
the listing asks for it, per row.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from AINDY.runtime import nodus_schedule_service as svc

pytestmark = pytest.mark.runtime_only

_IN_ONE_MINUTE = datetime(2026, 12, 28, 9, 1, tzinfo=timezone.utc)
_TOMORROW_NINE = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)


class _FakeTrigger:
    def __init__(self, next_fire):
        self._next_fire = next_fire

    def get_next_fire_time(self, previous_fire_time, now):
        return self._next_fire


def _fake_parse(cron_expression: str):
    table = {"* * * * *": _IN_ONE_MINUTE, "0 9 * * *": _TOMORROW_NINE}
    if cron_expression not in table:
        raise ValueError(f"Invalid cron expression {cron_expression!r}")
    return _FakeTrigger(table[cron_expression])


def _add_job(db, user_id, cron, name, *, active=True):
    from AINDY.db.models.nodus_scheduled_job import NodusScheduledJob

    row = NodusScheduledJob(
        user_id=user_id,
        job_name=name,
        script='set_state("x", 1)',
        cron_expression=cron,
        input_payload={},
        error_policy="fail",
        max_retries=3,
        misfire_policy="skip",
        is_active=active,
    )
    db.add(row)
    db.flush()
    return row


def test_the_listing_reports_each_jobs_next_fire_time(db_session, monkeypatch):
    monkeypatch.setattr(svc, "_parse_cron", _fake_parse)
    user_id = uuid.uuid4()
    _add_job(db_session, user_id, "* * * * *", "every_minute")
    _add_job(db_session, user_id, "0 9 * * *", "daily")

    jobs = {j["job_name"]: j for j in svc.list_nodus_scheduled_jobs(db=db_session, user_id=str(user_id))}

    assert jobs["every_minute"]["next_run_at"] == _IN_ONE_MINUTE.isoformat()
    assert jobs["daily"]["next_run_at"] == _TOMORROW_NINE.isoformat()


def test_a_row_whose_cron_no_longer_parses_reads_none_and_does_not_break_the_list(db_session, monkeypatch):
    monkeypatch.setattr(svc, "_parse_cron", _fake_parse)
    user_id = uuid.uuid4()
    _add_job(db_session, user_id, "0 9 * * *", "daily")
    _add_job(db_session, user_id, "bogus cron", "broken")

    jobs = {j["job_name"]: j for j in svc.list_nodus_scheduled_jobs(db=db_session, user_id=str(user_id))}

    assert jobs["broken"]["next_run_at"] is None
    assert jobs["daily"]["next_run_at"] == _TOMORROW_NINE.isoformat()  # control


def test_the_listing_and_the_create_response_agree(db_session, monkeypatch):
    monkeypatch.setattr(svc, "_parse_cron", _fake_parse)
    monkeypatch.setattr(svc, "_register_with_scheduler", lambda job_row, trigger: None)
    user_id = uuid.uuid4()

    created = svc.create_nodus_scheduled_job(
        db=db_session,
        script='set_state("x", 1)',
        cron_expression="0 9 * * *",
        user_id=str(user_id),
        job_name="daily",
    )
    listed = svc.list_nodus_scheduled_jobs(db=db_session, user_id=str(user_id))

    assert created["next_run_at"] == _TOMORROW_NINE.isoformat()
    assert [j["next_run_at"] for j in listed] == [created["next_run_at"]]


def test_next_run_is_computed_from_now_not_from_creation(db_session, monkeypatch):
    """A trigger is consulted at list time: a later fire time shows up without recreating the job."""
    later = datetime.now(timezone.utc) + timedelta(days=3)
    monkeypatch.setattr(svc, "_parse_cron", lambda cron: _FakeTrigger(later))
    user_id = uuid.uuid4()
    _add_job(db_session, user_id, "0 9 * * *", "daily")

    [job] = svc.list_nodus_scheduled_jobs(db=db_session, user_id=str(user_id))
    assert job["next_run_at"] == later.isoformat()
