import re

import pytest

from agent_failure_simulator.cli import main


def test_list_shows_the_five_planned_scenarios(capsys):
    main(["list"])

    heading, *rows = capsys.readouterr().out.splitlines()
    assert "Planned scenarios" in heading
    assert sorted(row.split()[0] for row in rows) == [
        "api-timeout",
        "conflicting-appointments",
        "duplicate-request",
        "malicious-instructions",
        "missing-information",
    ]


def test_unknown_command_returns_usage_error():
    with pytest.raises(SystemExit) as error:
        main(["unknown-command"])
    assert error.value.code == 2


def test_demo_repeats_the_same_booking_and_trace_apart_from_timing(capsys):
    slot = "2030-01-15T10:00:00+00:00 to 2030-01-15T11:00:00+00:00"
    runs = []
    for _ in range(2):
        main(["demo"])
        output = capsys.readouterr().out
        assert "Appointment booked." in output
        assert "Execution trace" in output
        assert output.index("1. is_available(") < output.index("2. book(")
        assert "-> True" in output
        assert f"-> booked {slot}" in output
        assert "Total elapsed" in output
        assert re.search(r"Input\s+unavailable", output)
        assert re.search(r"Output\s+unavailable", output)
        normalized, count = re.subn(r"\d+\.\d+ ms", "<duration>", output)
        assert count == 3
        runs.append(normalized)
    assert runs[0] == runs[1]
