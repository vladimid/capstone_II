from datetime import date

import pytest

from lottery.history import draws_path, load_draws
from lottery.rules import load_game

HEADER = "DrawDate,Ball 1,Ball 2,Ball 3,Ball 4,Ball 5,Ball 6,Bonus Ball,Round\n"
GAME = load_game("uk-lotto")


def write(tmp_path, *rows):
    path = tmp_path / "draws.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n")
    return path


def test_reads_both_date_styles_oldest_first(tmp_path):
    # Made-up draws, for testing only.
    path = write(tmp_path, "2026-07-01,1,2,3,4,5,6,7,2", "2026-07-01,11,12,13,14,15,16,17,1", "04-Feb-2026,9,8,7,6,5,4,3,")
    draws = load_draws(GAME, path)
    assert [(d.on, d.round) for d in draws] == [(date(2026, 2, 4), None), (date(2026, 7, 1), 1), (date(2026, 7, 1), 2)]
    assert draws[0].numbers == (4, 5, 6, 7, 8, 9) and draws[0].bonus == 3


@pytest.mark.parametrize("row", [
    "2026-07-01,1,2,3,4,5,60,7,1",   # outside the pool
    "2026-07-01,1,2,3,4,5,5,7,1",    # repeated ball
    "2026-07-01,1,2,3,4,5,6,6,1",    # bonus repeats a main ball
    "01/07/2026,1,2,3,4,5,6,7,1",    # ambiguous date
    "2026-07-01,1,2,3",              # missing balls
])
def test_bad_rows_name_the_line(tmp_path, row):
    with pytest.raises(ValueError, match="draws.csv, line 2"):
        load_draws(GAME, write(tmp_path, row))


def test_duplicate_draws_are_rejected(tmp_path):
    row = "2026-07-01,1,2,3,4,5,6,7,1"
    with pytest.raises(ValueError, match="duplicate"):
        load_draws(GAME, write(tmp_path, row, row))


def test_missing_file_says_where_to_put_it(tmp_path, monkeypatch):
    monkeypatch.setenv("LOTTERY_DATA_DIR", str(tmp_path))
    assert draws_path("uk-lotto") == tmp_path / "draws" / "uk_lotto.csv"
    with pytest.raises(ValueError, match="add a CSV file at"):
        load_draws(GAME)
