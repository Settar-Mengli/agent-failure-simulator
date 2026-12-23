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
    """A half-open time range [start, end), stored in UTC."""

    start: datetime
    end: datetime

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

    def book(self, start: datetime, end: datetime) -> Appointment:
        """Reserve a free range or raise ValueError if it overlaps a booking."""
        slot = Appointment(start, end)
        if self._overlaps(slot):
            raise ValueError("Appointment overlaps an existing booking")
        self._appointments.append(slot)
        return slot
