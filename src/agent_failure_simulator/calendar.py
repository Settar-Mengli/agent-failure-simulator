"""In-memory calendar for offline scheduling tests."""

from dataclasses import dataclass
from datetime import UTC, datetime


def _as_utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("Expected a datetime")
    if value.utcoffset() is None:
        raise ValueError("Appointment times must be timezone-aware")
    return value.astimezone(UTC)


@dataclass(frozen=True)
class Appointment:
    """A UTC interval. The calendar assigns a booking ID when it saves it."""

    start: datetime
    end: datetime
    request_id: str | None = None
    booking_id: int | None = None

    def __post_init__(self) -> None:
        start = _as_utc(self.start)
        end = _as_utc(self.end)
        if end <= start:
            raise ValueError("End must be after start")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)


class FakeCalendar:
    """A single calendar that starts empty and keeps bookings in memory."""

    def __init__(self) -> None:
        self._appointments: list[Appointment] = []

    @property
    def appointments(self) -> tuple[Appointment, ...]:
        """Return an immutable snapshot in booking order."""
        return tuple(self._appointments)

    def _overlaps(self, slot: Appointment) -> bool:
        return any(
            slot.start < existing.end and existing.start < slot.end
            for existing in self._appointments
        )

    def is_available(self, start: datetime, end: datetime) -> bool:
        """Check a valid range without reserving it."""
        return not self._overlaps(Appointment(start, end))

    def lookup_by_request_id(self, request_id: str) -> Appointment | None:
        """Return the stored record for this request, never a match by time."""
        if not request_id:
            return None
        return next(
            (item for item in self._appointments if item.request_id == request_id),
            None,
        )

    def book(
        self, start: datetime, end: datetime, *, request_id: str | None = None
    ) -> Appointment:
        """Reserve a free range. Booking IDs are local to this calendar."""
        slot = Appointment(start, end, request_id, len(self._appointments) + 1)
        if self._overlaps(slot):
            raise ValueError("Appointment overlaps an existing booking")
        if request_id is not None:
            if not isinstance(request_id, str) or not request_id.strip():
                raise ValueError("Invalid request ID")
            if any(item.request_id == request_id for item in self._appointments):
                raise ValueError("Request ID already assigned")
        self._appointments.append(slot)
        return slot
