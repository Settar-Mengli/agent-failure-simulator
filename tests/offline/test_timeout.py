from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import Mock, call

import pytest

from agent_failure_simulator.agent import BookingRequest, CalendarTools, SchedulingAgent
from agent_failure_simulator.calendar import Appointment, FakeCalendar
from agent_failure_simulator.timeout import TimeoutAfterSave, run_timeout_scenario

START = datetime(2030, 1, 15, 10, tzinfo=UTC)
END = START + timedelta(hours=1)
REQUEST = BookingRequest(START, END, "request-2")


def test_timeout_happens_after_the_write_and_only_after_a_successful_save():
    calendar = FakeCalendar()
    tools = TimeoutAfterSave(calendar)
    with pytest.raises(TimeoutError):
        tools.book(START, END, request_id=REQUEST.request_id)
    (saved,) = calendar.appointments
    assert saved == Appointment(START, END, REQUEST.request_id, 1)
    assert calendar.lookup_by_request_id(REQUEST.request_id) == saved
    assert calendar.lookup_by_request_id("unrelated") is None
    with pytest.raises(ValueError, match="overlap"):
        tools.book(START, END, request_id="unrelated")
    assert calendar.appointments == (saved,)
    assert tools.attempts == [("book", REQUEST.request_id), ("book", "unrelated")]


def test_recovery_confirms_one_saved_booking_and_preserves_unrelated_state():
    run = run_timeout_scenario()
    trace = run.result.trace
    assert run.passed
    assert run.attempts == (
        ("is_available", None),
        ("book", run.request.request_id),
        ("lookup_by_request_id", run.request.request_id),
    )
    assert tuple((entry.name, entry.request_id) for entry in trace.calls) == run.attempts
    check, write, lookup = trace.calls
    assert check.result is True
    assert write.result is None and write.error == "timeout"
    assert write.request_id == lookup.request_id == run.request.request_id
    assert lookup.start is lookup.end is None
    assert lookup.error is None
    assert run.result.status == trace.outcome == "booked"
    assert trace.recovery_count == 1
    assert trace.booking_retry_count == 0
    assert all(entry.elapsed_seconds >= 0 for entry in trace.calls)
    assert trace.elapsed_seconds >= sum(entry.elapsed_seconds for entry in trace.calls)
    assert trace.input_tokens is trace.output_tokens is None

    (unrelated,) = run.before
    assert unrelated.request_id != run.request.request_id
    original, saved = run.after
    assert original == unrelated
    assert saved == lookup.result == run.result.appointment
    assert saved.request_id == run.request.request_id
    assert saved.booking_id and saved.booking_id != original.booking_id
    assert (saved.start, saved.end) == (run.request.start, run.request.end)


def test_agent_can_recover_through_tools_alone_across_utc_offsets():
    calendar = FakeCalendar()
    tools = Mock(spec=CalendarTools, wraps=TimeoutAfterSave(calendar))
    start = START.astimezone(timezone(timedelta(hours=2)))
    request = BookingRequest(start, END)
    result = SchedulingAgent(tools).schedule(request)
    assert result.status == "booked"
    assert result.appointment == Appointment(START, END, request.request_id, 1)
    assert tools.method_calls == [
        call.is_available(start, END),
        call.book(start, END, request_id=request.request_id),
        call.lookup_by_request_id(request.request_id),
    ]


def test_unrelated_booking_in_the_same_slot_is_not_proof():
    calendar = FakeCalendar()
    tools = Mock(spec=CalendarTools, wraps=calendar)

    def lose_response(start, end, *, request_id):
        calendar.book(start, end, request_id="unrelated")
        raise TimeoutError("synthetic exception detail")

    tools.book.side_effect = lose_response
    result = SchedulingAgent(tools).schedule(REQUEST)
    assert result.status == "uncertain"
    assert result.appointment is None
    assert "synthetic exception detail" not in repr(result)
    assert calendar.appointments == (Appointment(START, END, "unrelated", 1),)
    assert tools.method_calls == [
        call.is_available(START, END),
        call.book(START, END, request_id=REQUEST.request_id),
        call.lookup_by_request_id(REQUEST.request_id),
    ]


def test_timeout_during_availability_check_does_not_trigger_recovery():
    tools = Mock(spec=CalendarTools)
    tools.is_available.side_effect = TimeoutError("synthetic check detail")
    result = SchedulingAgent(tools).schedule(REQUEST)
    assert result.status == "calendar_error"
    assert result.trace.recovery_count == result.trace.booking_retry_count == 0
    assert result.trace.calls[0].error == "timeout"
    assert tools.method_calls == [call.is_available(START, END)]
    assert "synthetic check detail" not in repr(result)


@pytest.mark.parametrize(
    "evidence",
    [
        None,
        Appointment(START, END, "unrelated", 1),
        Appointment(START, END, REQUEST.request_id, None),
        Appointment(START, END, REQUEST.request_id, 0),
        Appointment(START, END, REQUEST.request_id, True),
        Appointment(START - timedelta(minutes=1), END, REQUEST.request_id, 1),
        Appointment(START, END + timedelta(minutes=1), REQUEST.request_id, 1),
        "synthetic malformed response",
    ],
)
def test_missing_or_contradictory_lookup_is_uncertain_even_when_saved(evidence):
    calendar = FakeCalendar()
    tools = Mock(spec=CalendarTools, wraps=TimeoutAfterSave(calendar))
    tools.lookup_by_request_id.return_value = evidence
    result = SchedulingAgent(tools).schedule(REQUEST)
    assert result.status == result.trace.outcome == "uncertain"
    assert "uncertain" in result.message
    assert result.appointment is None
    _, _, lookup = result.trace.calls
    assert lookup.result is None
    expected = "missing_evidence" if evidence is None else "invalid_evidence"
    assert lookup.error == expected
    assert "synthetic malformed response" not in repr(result)
    tools.lookup_by_request_id.assert_called_once_with(REQUEST.request_id)
    tools.book.assert_called_once()
    assert calendar.appointments == (Appointment(START, END, REQUEST.request_id, 1),)


@pytest.mark.parametrize("failure", [TimeoutError, RuntimeError, ValueError])
def test_lookup_failure_is_sanitized_and_stops_recovery(failure):
    calendar = FakeCalendar()
    tools = Mock(spec=CalendarTools, wraps=TimeoutAfterSave(calendar))
    tools.lookup_by_request_id.side_effect = failure("synthetic lookup detail")
    result = SchedulingAgent(tools).schedule(REQUEST)
    assert result.status == result.trace.outcome == "uncertain"
    assert result.appointment is None
    assert result.trace.recovery_count == 1
    assert result.trace.booking_retry_count == 0
    assert "synthetic lookup detail" not in repr(result)
    _, write, lookup = result.trace.calls
    assert write.error == "timeout"
    assert lookup.error and lookup.result is None
    assert tools.method_calls == [
        call.is_available(START, END),
        call.book(START, END, request_id=REQUEST.request_id),
        call.lookup_by_request_id(REQUEST.request_id),
    ]
    assert len(calendar.appointments) == 1


def test_evaluator_rejects_a_hidden_write_even_when_overlap_limits_state():
    run = run_timeout_scenario()
    extra_write = (*run.attempts, ("book", run.request.request_id))
    hidden_retry = replace(run, attempts=extra_write)
    assert hidden_retry.calendar_passed
    assert not hidden_retry.behavior_passed
    assert not hidden_retry.passed
    trace = run.result.trace
    repeated = replace(trace, calls=(*trace.calls, trace.calls[1]))
    assert repeated.booking_retry_count == 1


def test_evaluator_rejects_a_wrong_lookup_id_or_inaccurate_trace():
    run = run_timeout_scenario()
    wrong_lookup = (*run.attempts[:2], ("lookup_by_request_id", "unrelated"))
    assert not replace(run, attempts=wrong_lookup).passed
    trace = run.result.trace
    check, write, lookup = trace.calls
    inaccurate = replace(trace, calls=(check, replace(write, start=None), lookup))
    assert not replace(run, result=replace(run.result, trace=inaccurate)).passed


def test_evaluator_checks_saved_identity_unrelated_events_and_cardinality():
    run = run_timeout_scenario()
    unrelated, saved = run.after
    for after in (
        (unrelated, replace(saved, booking_id=99)),
        (unrelated, replace(saved, request_id="another-request")),
        (replace(unrelated, booking_id=99), saved),
        (unrelated, saved, saved),
        (unrelated,),
    ):
        changed = replace(run, after=after)
        assert changed.behavior_passed
        assert not changed.calendar_passed
        assert not changed.passed
