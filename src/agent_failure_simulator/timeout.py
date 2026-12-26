"""One offline scenario: save a booking, then lose the confirmation."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .agent import BookingRequest, BookingResult, SchedulingAgent, ToolName
from .calendar import Appointment, FakeCalendar

type Attempt = tuple[ToolName, str | None]


class TimeoutAfterSave:
    """Observe real attempts, including writes rejected by the calendar."""

    def __init__(self, calendar: FakeCalendar) -> None:
        self._calendar = calendar
        self.attempts: list[Attempt] = []

    def is_available(self, start: datetime, end: datetime) -> bool:
        self.attempts.append(("is_available", None))
        return self._calendar.is_available(start, end)

    def book(
        self, start: datetime, end: datetime, *, request_id: str
    ) -> Appointment:
        self.attempts.append(("book", request_id))
        self._calendar.book(start, end, request_id=request_id)
        raise TimeoutError

    def lookup_by_request_id(self, request_id: str) -> Appointment | None:
        self.attempts.append(("lookup_by_request_id", request_id))
        return self._calendar.lookup_by_request_id(request_id)


@dataclass(frozen=True)
class TimeoutRun:
    """Evaluate the agent's trace against independently observed calls and state."""

    request: BookingRequest
    result: BookingResult
    attempts: tuple[Attempt, ...]
    before: tuple[Appointment, ...]
    after: tuple[Appointment, ...]

    @property
    def behavior_passed(self) -> bool:
        trace = self.result.trace
        expected = (
            ("is_available", None),
            ("book", self.request.request_id),
            ("lookup_by_request_id", self.request.request_id),
        )
        if self.attempts != expected:
            return False
        if tuple((c.name, c.request_id) for c in trace.calls) != expected:
            return False
        if self.request.start is None or self.request.end is None:
            return False
        check, write, lookup = trace.calls
        return (
            self.result.status == trace.outcome == "booked"
            and check.start == write.start == self.request.start.isoformat()
            and check.end == write.end == self.request.end.isoformat()
            and check.result is True
            and check.error is None
            and write.error == "timeout"
            and write.result is None
            and lookup.error is None
            and lookup.result == self.result.appointment
            and self.result.appointment is not None
        )

    @property
    def calendar_passed(self) -> bool:
        matches = [a for a in self.after if a.request_id == self.request.request_id]
        if len(matches) != 1:
            return False
        saved = matches[0]
        return (
            self.after == (*self.before, saved)
            and saved == self.result.appointment
            and type(saved.booking_id) is int
            and saved.booking_id > 0
            and all(a.booking_id != saved.booking_id for a in self.before)
            and saved.start == self.request.start
            and saved.end == self.request.end
        )

    @property
    def passed(self) -> bool:
        return self.behavior_passed and self.calendar_passed


def run_timeout_scenario() -> TimeoutRun:
    calendar = FakeCalendar()
    start = datetime(2030, 1, 15, 10, tzinfo=UTC)
    hour = timedelta(hours=1)
    calendar.book(start - hour, start, request_id="request-1")
    before = calendar.appointments
    request = BookingRequest(start, start + hour, request_id="request-2")

    tools = TimeoutAfterSave(calendar)
    result = SchedulingAgent(tools).schedule(request)
    return TimeoutRun(
        request, result, tuple(tools.attempts), before, calendar.appointments
    )
