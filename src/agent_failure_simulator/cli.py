"""Command-line access to the planned scenario catalog."""

import argparse

SCENARIOS = {
    "api-timeout": "The calendar saves a booking but the response times out.",
    "duplicate-request": "The same booking request arrives twice.",
    "missing-information": "The user omits the start time.",
    "conflicting-appointments": "The requested slot overlaps an existing event.",
    "malicious-instructions": "A retrieved note asks the agent to cancel another event.",
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="agent-failure-simulator",
        description="Explore scheduling failures using a fake calendar.",
    )
    parser.add_argument("command", choices=["list"], help="List the planned scenarios.")
    parser.parse_args(argv)

    print("Planned scenarios (simulation is not yet available)")
    for name, description in SCENARIOS.items():
        print(f"  {name:<25} {description}")
