import pytest

from lottery.benchmark import run_benchmark
from lottery.cli import main
from lottery.odds import expected_value

NUMBERS = [str(n) for n in (3, 7, 12, 18, 23, 29, 34, 41, 47, 55)]


def test_benchmark_compares_like_with_like(rules):
    b = run_benchmark(rules, range(1, 10), budget=30, samples=10)
    rows = {row.strategy: row for row in b.rows}
    assert rows["greedy"].guaranteed and rows["optimised"].guaranteed
    assert any(s.startswith("full:") for s in b.skipped)  # 84 lines do not fit 15
    random_rows = [row for row in b.rows if row.strategy.startswith("random")]
    assert [row.lines for row in random_rows] == [rows["optimised"].lines, 15]
    same_spend = random_rows[0]
    assert rows["optimised"].p_match > same_spend.p_match
    # Better coverage never changes the average loss per line.
    assert same_spend.expected_loss == rows["optimised"].expected_loss
    assert rows["greedy"].expected_loss == rows["greedy"].lines * expected_value(rules).expected_loss


def test_wheel_command_claims_only_checked_guarantees(capsys):
    main(["wheel", *NUMBERS, "--budget", "30", "--date", "2026-12-01"])
    assert "GUARANTEED, all 120 cases checked" in capsys.readouterr().out
    main(["wheel", *NUMBERS, "--budget", "10", "--date", "2026-12-01"])
    out = capsys.readouterr().out
    assert "NOT guaranteed" in out and "Example that fails" in out


def test_odds_command(capsys):
    main(["odds", "--date", "2025-01-01"])
    assert "free ticket" in capsys.readouterr().out


def test_bad_input_is_a_clean_error(capsys):
    with pytest.raises(SystemExit):
        main(["wheel", "1", "2", "3"])
    assert "Select at least 6 numbers" in capsys.readouterr().err


def test_saved_wheel_feeds_the_other_commands(tmp_path, capsys):
    path = str(tmp_path / "wheel.txt")
    main(["wheel", *NUMBERS, "--budget", "30", "--save", path])
    with pytest.raises(SystemExit):  # an existing file is never overwritten
        main(["wheel", *NUMBERS, "--budget", "30", "--save", path])
    capsys.readouterr()

    main(["groups", "--file", path])
    assert "10 lines use 10 different numbers" in capsys.readouterr().out
    main(["syndicate", "--file", path, "--member", "Ana:2", "--member", "Ben", "--prize", "100"])
    out = capsys.readouterr().out
    assert "pays 13.33, receives 66.67" in out and "pays 6.67, receives 33.33" in out
    main(["simulate", "--file", path, "--entries", "1000"])
    assert "does not predict draws" in capsys.readouterr().out
