from datetime import UTC, datetime, timedelta, timezone

import pytest

from agent_failure_simulator.calendar import FakeCalendar

PLUS_TWO = timezone(timedelta(hours=2))


def at(hour, minute=0, *, tz=UTC):
    return datetime(2030, 1, 15, hour, minute, tzinfo=tz)


def test_availability_is_read_only_and_bookings_are_local_to_one_calendar():
    calendar = FakeCalendar()
    assert calendar.is_available(at(10), at(11))
    assert calendar.appointments == ()

    booking = calendar.book(at(10), at(11))
    assert (booking.start, booking.end) == (at(10), at(11))
    assert calendar.appointments == (booking,)
    assert not calendar.is_available(at(10), at(11))
    assert FakeCalendar().is_available(at(10), at(11))


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (at(9, 30), at(10, 30)),   # Starts before the booking
        (at(10, 30), at(11, 30)),  # Ends after the booking
        (at(10), at(11)),          # Same interval
        (at(10, 15), at(10, 45)),  # Inside the booking
        (at(9), at(12)),           # Contains the booking
    ],
)
def test_overlap_is_rejected_without_changing_the_calendar(start, end):
    calendar = FakeCalendar()
    original = calendar.book(at(10), at(11))

    assert not calendar.is_available(start, end)
    with pytest.raises(ValueError, match="overlap"):
        calendar.book(start, end)
    assert calendar.appointments == (original,)


def test_back_to_back_bookings_are_allowed_on_both_sides():
    calendar = FakeCalendar()
    middle = calendar.book(at(10), at(11))

    assert calendar.is_available(at(9), at(10))
    before = calendar.book(at(9), at(10))
    assert calendar.is_available(at(11), at(12))
    after = calendar.book(at(11), at(12))

    assert calendar.appointments == (middle, before, after)
    assert not calendar.is_available(at(11, 30), at(12, 30))


def test_ranges_and_overlaps_use_instants_across_timezones():
    calendar = FakeCalendar()
    # Noon at UTC+02:00 is 10:00 UTC, before the 11:00 UTC end.
    booking = calendar.book(at(12, tz=PLUS_TWO), at(11))
    assert booking.start.tzinfo is UTC
    assert booking.start == at(10)
    assert not calendar.is_available(at(10), at(11))
    with pytest.raises(ValueError, match="overlap"):
        calendar.book(at(10), at(11))
    assert calendar.is_available(at(13, tz=PLUS_TWO), at(14, tz=PLUS_TWO))


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (at(10), at(10), "after start"),
        (at(11), at(10), "after start"),
        (at(10), at(12, tz=PLUS_TWO), "after start"),
        (at(10), at(11, tz=PLUS_TWO), "after start"),
        (at(10, tz=None), at(11), "timezone-aware"),
        (at(10), at(11, tz=None), "timezone-aware"),
        (at(10, tz=None), at(11, tz=None), "timezone-aware"),
    ],
)
def test_both_operations_reject_invalid_ranges(start, end, message):
    calendar = FakeCalendar()
    with pytest.raises(ValueError, match=message):
        calendar.is_available(start, end)
    with pytest.raises(ValueError, match=message):
        calendar.book(start, end)
    assert calendar.appointments == ()
