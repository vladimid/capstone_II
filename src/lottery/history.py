"""Historical draw results, read from a CSV file that you supply.

No results ship with the project, so nothing here is ever invented. Put a file at
``data/draws/<game>.csv`` (``uk_lotto.csv``), or set ``LOTTERY_DATA_DIR``.

Expected columns: ``DrawDate``, ``Ball 1`` .. ``Ball N``, and optionally ``Bonus Ball``
and ``Round``. Other columns are ignored. Dates may be ``2026-02-04`` or ``04-Feb-2026``.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from lottery.groups import check_numbers
from lottery.rules import Game

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Draw:
    on: date
    numbers: tuple[int, ...]
    bonus: int | None
    round: int | None


def draws_path(game_id: str) -> Path:
    base = Path(os.environ.get("LOTTERY_DATA_DIR") or DEFAULT_DATA_DIR)
    return base / "draws" / f"{game_id.replace('-', '_')}.csv"


def _parse_date(text: str) -> date:
    for pattern in ("%Y-%m-%d", "%d-%b-%Y"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            pass
    raise ValueError(f"unknown date {text!r}")


def load_draws(game: Game, path: Path | None = None) -> tuple[Draw, ...]:
    """Every draw in the file, oldest first, each checked against the rules of its date."""
    path = path or draws_path(game.id)
    if not path.is_file():
        raise ValueError(f"No historical draws for {game.name}: add a CSV file at {path}")
    draws = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                on = _parse_date(row["DrawDate"])
                r = game.rules_on(on)
                balls = [int(row[f"Ball {i}"]) for i in range(1, r.main.drawn + 1)]
                numbers = check_numbers(r, balls)
                bonus = int(row["Bonus Ball"]) if row.get("Bonus Ball") else None
                if bonus is not None and (bonus in numbers or not 1 <= bonus <= r.main.pool):
                    raise ValueError(f"bad bonus ball {bonus}")
                draws.append(Draw(on, numbers, bonus, int(row["Round"]) if row.get("Round") else None))
            except (KeyError, TypeError, ValueError) as e:
                raise ValueError(f"{path.name}, line {reader.line_num}: {e}") from None
    if len({(d.on, d.round, d.numbers) for d in draws}) != len(draws):
        raise ValueError(f"{path.name}: duplicate draws")
    return tuple(sorted(draws, key=lambda d: (d.on, d.round or 0)))
