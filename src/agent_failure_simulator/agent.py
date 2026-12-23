"""Rule-based scheduling with an independent trace for each request."""

from dataclasses import dataclass
from datetime import datetime
from time import monotonic
from typing import Literal

from .calendar import Appointment, FakeCalendar

type ToolName = Literal["is_available", "book"]
type Status = Literal[
    "booked", "conflict", "needs_clarification", "invalid_request", "calendar_error"
]


@dataclass(frozen=True)
class BookingRequest:
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True)
class ToolCall:
    name: ToolName
    start: str
    end: str
    result: bool | Appointment | None
    error: str | None
    elapsed_seconds: float


@dataclass(frozen=True)
class ExecutionTrace:
    """One run's ordered calls and duration. None means token usage is unavailable."""

    calls: tuple[ToolCall, ...]
    elapsed_seconds: float
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class BookingResult:
    status: Status
    message: str
    trace: ExecutionTrace
    appointment: Appointment | None = None


class SchedulingAgent:
    def __init__(self, calendar: FakeCalendar) -> None:
        self._calendar = calendar

    def _call(self, name: ToolName, start: datetime, end: datetime) -> ToolCall:
        result = None
        error = None
        started = monotonic()
        try:
            if name == "is_available":
                result = self._calendar.is_available(start, end)
            else:
                result = self._calendar.book(start, end)
        except (TypeError, ValueError, OverflowError):
            error = "invalid_slot" if name == "is_available" else "booking_rejected"
        except Exception:
            # Never copy arbitrary tool exception text into a trace or reply.
            error = "calendar_error"
        elapsed = monotonic() - started
        return ToolCall(
            name=name,
            start=start.isoformat(),
            end=end.isoformat(),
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
            trace = ExecutionTrace(tuple(calls), monotonic() - started)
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

        check = self._call("is_available", start, end)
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

        booking = self._call("book", start, end)
        calls.append(booking)
        if not isinstance(booking.result, Appointment):
            return finish("calendar_error", "Could not confirm the booking.")
        return finish("booked", "Appointment booked.", booking.result)
