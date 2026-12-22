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
