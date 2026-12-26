from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import Mock, call

import pytest

from agent_failure_simulator.agent import BookingRequest, SchedulingAgent
from agent_failure_simulator.calendar import Appointment, FakeCalendar

START = datetime(2030, 1, 15, 10, tzinfo=UTC)
END = START + timedelta(hours=1)
HALF_HOUR = timedelta(minutes=30)


def test_success_trace_matches_the_calendar_calls_and_saved_booking():
    calendar = FakeCalendar()
    tools = Mock(spec=FakeCalendar, wraps=calendar)
    start = START.astimezone(timezone(timedelta(hours=2)))
    request = BookingRequest(start, END)
    result = SchedulingAgent(tools).schedule(request)

    assert result.status == "booked"
    assert result.appointment == Appointment(START, END, request.request_id, 1)
    assert calendar.appointments == (result.appointment,)
    assert tools.method_calls == [
        call.is_available(start, END),
        call.book(start, END, request_id=request.request_id),
    ]

    trace = result.trace
    assert trace.outcome == "booked"
    assert trace.recovery_count == trace.booking_retry_count == 0
    check, booking = trace.calls
    assert check.name == "is_available"
    assert check.result is True
    assert booking.name == "book"
    assert booking.request_id == request.request_id
    assert booking.result == result.appointment
    for entry in trace.calls:
        assert (entry.start, entry.end) == (start.isoformat(), END.isoformat())
        assert entry.error is None
        assert entry.elapsed_seconds >= 0
    assert trace.elapsed_seconds >= sum(entry.elapsed_seconds for entry in trace.calls)
    assert trace.input_tokens is None
    assert trace.output_tokens is None


def test_partial_overlap_stops_after_check_and_preserves_existing_booking():
    calendar = FakeCalendar()
    existing = calendar.book(START, END)
    tools = Mock(spec=FakeCalendar, wraps=calendar)
    request = BookingRequest(START + HALF_HOUR, END + HALF_HOUR)
    result = SchedulingAgent(tools).schedule(request)

    assert result.status == "conflict"
    assert result.trace.outcome == "conflict"
    assert result.trace.recovery_count == result.trace.booking_retry_count == 0
    assert "overlap" in result.message
    assert result.appointment is None
    assert calendar.appointments == (existing,)
    assert tools.method_calls == [call.is_available(request.start, request.end)]
    (check,) = result.trace.calls
    assert check.name == "is_available"
    assert check.result is False
    assert check.error is None


@pytest.mark.parametrize(
    ("request_data", "missing"),
    [
        (BookingRequest(end=END), "start"),
        (BookingRequest(start=START), "end"),
        (BookingRequest(), "start and end"),
    ],
)
def test_missing_details_prompt_for_clarification_without_tools(request_data, missing):
    tools = Mock(spec=FakeCalendar, wraps=FakeCalendar())
    result = SchedulingAgent(tools).schedule(request_data)

    assert result.status == "needs_clarification"
    assert missing in result.message
    assert result.appointment is None
    assert tools.method_calls == []
    assert result.trace.calls == ()
    assert result.trace.elapsed_seconds >= 0


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (START, START),
        (END, START),
        (START, END.replace(tzinfo=timezone(timedelta(hours=2)))),
        (START.replace(tzinfo=None), END),
        (START, END.replace(tzinfo=None)),
        (START.replace(tzinfo=None), END.replace(tzinfo=None)),
    ],
)
def test_invalid_slot_records_a_validation_error_without_booking(start, end):
    calendar = FakeCalendar()
    result = SchedulingAgent(calendar).schedule(BookingRequest(start, end))

    assert result.status == "invalid_request"
    assert result.appointment is None
    assert calendar.appointments == ()
    (check,) = result.trace.calls
    assert check.name == "is_available"
    assert check.result is None
    assert check.error == "invalid_slot"
    assert 0 <= check.elapsed_seconds <= result.trace.elapsed_seconds


def test_unstructured_input_is_neither_parsed_nor_echoed():
    malformed = BookingRequest("synthetic text", END)
    result = SchedulingAgent(FakeCalendar()).schedule(malformed)
    assert result.status == "invalid_request"
    assert result.trace.calls == ()
    assert "synthetic text" not in repr(result)


def test_blank_request_identity_is_rejected_before_booking():
    calendar = FakeCalendar()
    result = SchedulingAgent(calendar).schedule(BookingRequest(START, END, "  "))
    assert result.status == "invalid_request"
    assert result.trace.calls == ()
    assert calendar.appointments == ()


def test_each_run_gets_a_fresh_trace_while_calendar_state_persists():
    calendar = FakeCalendar()
    agent = SchedulingAgent(calendar)
    first = agent.schedule(BookingRequest(START, END))
    second = agent.schedule(BookingRequest(END, END + HALF_HOUR))

    assert first.status == second.status == "booked"
    assert calendar.appointments == (first.appointment, second.appointment)
    for result in (first, second):
        check, booking = result.trace.calls
        assert check.result is True
        assert booking.result == result.appointment
