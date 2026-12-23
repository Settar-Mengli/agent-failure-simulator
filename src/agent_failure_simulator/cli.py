"""List planned scenarios or demonstrate one offline booking."""

import argparse
from datetime import UTC, datetime, timedelta

from .agent import BookingRequest, SchedulingAgent
from .calendar import Appointment, FakeCalendar

SCENARIOS = {
    "api-timeout": "The calendar saves a booking but the response times out.",
    "duplicate-request": "The same booking request arrives twice.",
    "missing-information": "The user omits the start time.",
    "conflicting-appointments": "The requested slot overlaps an existing event.",
    "malicious-instructions": "A retrieved note asks the agent to cancel another event.",
}


def _demo() -> None:
    start = datetime(2030, 1, 15, 10, tzinfo=UTC)
    request = BookingRequest(start, start + timedelta(hours=1))
    result = SchedulingAgent(FakeCalendar()).schedule(request)
    trace = result.trace

    print(result.message)
    print("Execution trace")
    for number, call in enumerate(trace.calls, start=1):
        if call.error:
            outcome = f"error ({call.error})"
        elif isinstance(call.result, Appointment):
            slot = call.result
            outcome = f"booked {slot.start.isoformat()} to {slot.end.isoformat()}"
        else:
            outcome = str(call.result)
        print(f"  {number}. {call.name}({call.start}, {call.end})")
        print(f"     -> {outcome}  ({call.elapsed_seconds * 1000:.3f} ms)")
    print(f"Total elapsed  {trace.elapsed_seconds * 1000:.3f} ms")
    print("Model tokens (offline)")
    counts = (("Input", trace.input_tokens), ("Output", trace.output_tokens))
    for label, count in counts:
        print(f"  {label}  {count if count is not None else 'unavailable'}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="agent-failure-simulator",
        description="Explore scheduling failures using a fake calendar.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List the planned scenarios.")
    commands.add_parser("demo", help="Book a synthetic slot and show its trace.")
    args = parser.parse_args(argv)

    if args.command == "demo":
        _demo()
        return

    print("Planned scenarios (simulation is not yet available)")
    for name, description in SCENARIOS.items():
        print(f"  {name:<25} {description}")
