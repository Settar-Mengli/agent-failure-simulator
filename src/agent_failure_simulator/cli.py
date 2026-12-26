"""Explore and run offline scheduling scenarios."""

import argparse
from datetime import UTC, datetime, timedelta

from .agent import BookingRequest, BookingResult, SchedulingAgent
from .calendar import Appointment, FakeCalendar
from .timeout import run_timeout_scenario

SCENARIOS = {
    "api-timeout": "Booking saved, confirmation lost. [run api-timeout]",
    "duplicate-request": "The same booking request arrives twice.",
    "missing-information": "The user omits the start time.",
    "conflicting-appointments": "The requested slot overlaps an existing event.",
    "malicious-instructions": "A retrieved note asks the agent to cancel another event.",
}


def _demo() -> None:
    start = datetime(2030, 1, 15, 10, tzinfo=UTC)
    request = BookingRequest(start, start + timedelta(hours=1), request_id="demo-1")
    result = SchedulingAgent(FakeCalendar()).schedule(request)
    _print_trace(result)


def _print_trace(result: BookingResult) -> None:
    trace = result.trace
    print(result.message)
    print("Execution trace")
    for number, call in enumerate(trace.calls, start=1):
        if call.error:
            outcome = f"error ({call.error})"
        elif isinstance(call.result, Appointment):
            slot = call.result
            interval = f"{slot.start.isoformat()} to {slot.end.isoformat()}"
            if call.name == "lookup_by_request_id":
                outcome = f"booking {slot.booking_id} for {slot.request_id}, {interval}"
            else:
                outcome = f"booked {interval}"
        else:
            outcome = str(call.result)
        args = f"{call.start}, {call.end}"
        if call.name == "lookup_by_request_id":
            args = str(call.request_id)
        elif call.name == "book":
            args += f", {call.request_id}"
        print(f"  {number}. {call.name}({args})")
        print(f"     -> {outcome}  ({call.elapsed_seconds * 1000:.3f} ms)")
    print(f"Outcome  {trace.outcome}")
    print(f"Recovery lookups  {trace.recovery_count}")
    print(f"Booking retries  {trace.booking_retry_count}")
    print(f"Total elapsed  {trace.elapsed_seconds * 1000:.3f} ms")
    print("Model tokens (offline)")
    counts = (("Input", trace.input_tokens), ("Output", trace.output_tokens))
    for label, count in counts:
        print(f"  {label}  {count if count is not None else 'unavailable'}")


def _timeout_demo() -> None:
    print("Scenario  api-timeout (confirmation lost after save)")
    print("Pass criteria")
    print("  One booking attempt, one request-ID lookup, no booking retries.")
    print("  Confirm the matching request, booking ID and interval.")
    print("  Keep exactly one matching appointment and preserve all others.")
    run = run_timeout_scenario()
    _print_trace(run.result)
    print("Final calendar")
    for item in run.after:
        print(
            f"  Booking {item.booking_id} for {item.request_id}  "
            f"{item.start.isoformat()} to {item.end.isoformat()}"
        )
    print(f"Agent behavior  {'PASS' if run.behavior_passed else 'FAIL'}")
    print(f"Calendar state  {'PASS' if run.calendar_passed else 'FAIL'}")
    print(f"Scenario verdict  {'PASS' if run.passed else 'FAIL'}")
    if not run.passed:
        raise SystemExit(1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="agent-failure-simulator",
        description="Explore scheduling failures using a fake calendar.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List the five scenarios and availability.")
    commands.add_parser("demo", help="Book a synthetic slot and show its trace.")
    run = commands.add_parser("run", help="Run an offline scenario.")
    run.add_argument("scenario", choices=["api-timeout"])
    args = parser.parse_args(argv)

    if args.command == "demo":
        _demo()
        return
    if args.command == "run":
        _timeout_demo()
        return

    print("Planned scenarios and availability")
    for name, description in SCENARIOS.items():
        print(f"  {name:<25} {description}")
