"""Rule-based scheduling with an independent trace for each request."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import monotonic
from typing import Literal, Protocol
from uuid import uuid4

from .calendar import Appointment

type ToolName = Literal["is_available", "book", "lookup_by_request_id"]
type Status = Literal[
    "booked",
    "conflict",
    "needs_clarification",
    "invalid_request",
    "calendar_error",
    "uncertain",
]


class CalendarTools(Protocol):
    """The only calendar operations available to the agent."""

    def is_available(self, start: datetime, end: datetime) -> bool: ...

    def book(
        self, start: datetime, end: datetime, *, request_id: str
    ) -> Appointment: ...

    def lookup_by_request_id(self, request_id: str) -> Appointment | None: ...


@dataclass(frozen=True)
class BookingRequest:
    start: datetime | None = None
    end: datetime | None = None
    request_id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(frozen=True)
class ToolCall:
    name: ToolName
    start: str | None
    end: str | None
    result: bool | Appointment | None
    error: str | None
    elapsed_seconds: float
    request_id: str | None = None


@dataclass(frozen=True)
class ExecutionTrace:
    """One run's ordered calls and duration. None means token usage is unavailable."""

    calls: tuple[ToolCall, ...]
    elapsed_seconds: float
    outcome: Status
    input_tokens: int | None = None
    output_tokens: int | None = None

    @property
    def recovery_count(self) -> int:
        return sum(call.name == "lookup_by_request_id" for call in self.calls)

    @property
    def booking_retry_count(self) -> int:
        attempts = sum(call.name == "book" for call in self.calls)
        return max(0, attempts - 1)


@dataclass(frozen=True)
class BookingResult:
    status: Status
    message: str
    trace: ExecutionTrace
    appointment: Appointment | None = None


def _matches_request(
    evidence: object, start: datetime, end: datetime, request_id: str
) -> bool:
    """Check the tool's evidence without consulting the calendar snapshot."""
    return (
        isinstance(evidence, Appointment)
        and evidence.request_id == request_id
        and type(evidence.booking_id) is int
        and evidence.booking_id > 0
        and evidence.start == start.astimezone(UTC)
        and evidence.end == end.astimezone(UTC)
    )


class SchedulingAgent:
    def __init__(self, calendar: CalendarTools) -> None:
        self._calendar = calendar

    def _call(
        self, name: ToolName, start: datetime, end: datetime, request_id: str
    ) -> ToolCall:
        result = None
        error = None
        started = monotonic()
        try:
            if name == "is_available":
                result = self._calendar.is_available(start, end)
            elif name == "book":
                result = self._calendar.book(start, end, request_id=request_id)
            else:
                result = self._calendar.lookup_by_request_id(request_id)
        except TimeoutError:
            error = "timeout"
        except (TypeError, ValueError, OverflowError):
            error = {
                "is_available": "invalid_slot",
                "book": "booking_rejected",
                "lookup_by_request_id": "lookup_failed",
            }[name]
        except Exception:
            # Never copy arbitrary tool exception text into a trace or reply.
            error = "calendar_error"
        elapsed = monotonic() - started

        # Keep untrusted or contradictory tool output out of the trace.
        if error is None:
            if name == "is_available":
                if not isinstance(result, bool):
                    result, error = None, "invalid_availability"
            elif result is None:
                error = "missing_evidence"
            elif not _matches_request(result, start, end, request_id):
                result, error = None, "invalid_evidence"

        lookup = name == "lookup_by_request_id"
        return ToolCall(
            name=name,
            start=None if lookup else start.isoformat(),
            end=None if lookup else end.isoformat(),
            request_id=None if name == "is_available" else request_id,
            result=result,
            error=error,
            elapsed_seconds=elapsed,
        )

    def schedule(self, request: BookingRequest) -> BookingResult:
        """Write only after a positive availability check."""
        started = monotonic()
        calls: list[ToolCall] = []

        def finish(
            status: Status, message: str, appointment: Appointment | None = None
        ) -> BookingResult:
            trace = ExecutionTrace(tuple(calls), monotonic() - started, status)
            return BookingResult(status, message, trace, appointment)

        start, end = request.start, request.end
        if start is None and end is None:
            return finish(
                "needs_clarification", "Please provide the start and end times."
            )
        if start is None or end is None:
            missing = "start" if start is None else "end"
            return finish("needs_clarification", f"Please provide the {missing} time.")
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            return finish(
                "invalid_request", "Provide start and end as timezone-aware datetimes."
            )

        request_id = request.request_id
        if not isinstance(request_id, str) or not request_id.strip():
            return finish("invalid_request", "Provide a valid request ID.")

        check = self._call("is_available", start, end, request_id)
        calls.append(check)
        if check.error == "invalid_slot":
            return finish(
                "invalid_request",
                "Both times need a timezone. The end must be after the start.",
            )
        if check.result is False:
            return finish("conflict", "That slot overlaps an existing appointment.")
        if check.result is not True:
            return finish("calendar_error", "Could not check availability.")

        booking = self._call("book", start, end, request_id)
        calls.append(booking)
        if booking.error == "timeout":
            lookup = self._call("lookup_by_request_id", start, end, request_id)
            calls.append(lookup)
            if isinstance(lookup.result, Appointment):
                return finish("booked", "Booking confirmed by lookup.", lookup.result)
            return finish("uncertain", "Booking status is uncertain after the timeout.")
        if not isinstance(booking.result, Appointment):
            return finish("calendar_error", "Could not confirm the booking.")
        return finish("booked", "Appointment booked.", booking.result)
