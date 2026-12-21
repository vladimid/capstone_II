"""Game rules: versioned, configuration-driven lottery definitions.

Games live as TOML files in ``lottery/games``. Adding a lottery (EuroMillions,
Thunderball, ...) means adding a file, not changing the maths engine.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from importlib import resources
from typing import Literal

PrizeKind = Literal["fixed", "free_ticket", "jackpot"]
BonusMode = Literal["same_pool", "separate_pool"]


class RulesError(ValueError):
    """Raised for an invalid game definition or an unknown game/date."""


@dataclass(frozen=True)
class MainDraw:
    pool: int
    drawn: int
    picks: int


@dataclass(frozen=True)
class BonusDraw:
    """Extra balls.

    ``same_pool``: drawn from the main balls left after the main draw (UK Lotto
    bonus ball); the player does not pick them separately.
    ``separate_pool``: drawn from their own pool, and the player picks ``picks``
    of them (EuroMillions Lucky Stars, Powerball).
    """

    mode: BonusMode
    drawn: int
    pool: int | None = None
    picks: int | None = None


@dataclass(frozen=True)
class Prize:
    kind: PrizeKind
    amount: float | None = None


@dataclass(frozen=True)
class Tier:
    name: str
    main: int
    bonus: int | None  # None = any number of bonus matches
    prize: Prize


@dataclass(frozen=True)
class RuleVersion:
    game_id: str
    game_name: str
    currency: str
    label: str
    effective_from: date
    effective_to: date | None
    price_per_line: float
    rounds_per_line: int
    jackpot_shared_across_rounds: bool
    main: MainDraw
    bonus: BonusDraw | None
    tiers: tuple[Tier, ...]
    source: str
    verified: bool

    def covers(self, on: date) -> bool:
        return self.effective_from <= on and (self.effective_to is None or on <= self.effective_to)


@dataclass(frozen=True)
class Game:
    id: str
    name: str
    operator: str
    currency: str
    versions: tuple[RuleVersion, ...]

    def rules_on(self, on: date | None = None) -> RuleVersion:
        on = on or date.today()
        for version in self.versions:
            if version.covers(on):
                return version
        raise RulesError(f"No {self.name} rules are configured for {on.isoformat()}")


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RulesError(msg)


def _parse_version(game: dict, raw: dict) -> RuleVersion:
    where = f"{game['id']} / {raw.get('label', '?')}"
    m = raw["main"]
    main = MainDraw(pool=m["pool"], drawn=m["drawn"], picks=m["picks"])
    _require(0 < main.drawn <= main.pool and 0 < main.picks <= main.pool, f"{where}: bad main draw")

    bonus = None
    if "bonus" in raw:
        b = raw["bonus"]
        bonus = BonusDraw(mode=b["mode"], drawn=b["drawn"], pool=b.get("pool"), picks=b.get("picks"))
        if bonus.mode == "same_pool":
            _require(main.drawn + bonus.drawn <= main.pool, f"{where}: too many bonus balls")
        elif bonus.mode == "separate_pool":
            _require(bonus.pool is not None and bonus.picks is not None, f"{where}: separate_pool needs pool and picks")
            _require(0 < bonus.drawn <= bonus.pool and 0 < bonus.picks <= bonus.pool, f"{where}: bad bonus draw")
        else:
            raise RulesError(f"{where}: unknown bonus mode {bonus.mode!r}")

    tiers = []
    for t in raw["tiers"]:
        prize = Prize(kind=t["prize"]["kind"], amount=t["prize"].get("amount"))
        tier = Tier(name=t["name"], main=t["main"], bonus=t.get("bonus"), prize=prize)
        _require(0 <= tier.main <= min(main.drawn, main.picks), f"{where}: tier {tier.name!r} main out of range")
        if tier.bonus is not None:
            _require(bonus is not None, f"{where}: tier {tier.name!r} uses a bonus but the game has none")
            _require(0 <= tier.bonus <= bonus.drawn, f"{where}: tier {tier.name!r} bonus out of range")
        _require(prize.kind in ("fixed", "free_ticket", "jackpot"), f"{where}: unknown prize kind {prize.kind!r}")
        _require(prize.kind != "fixed" or prize.amount is not None, f"{where}: fixed prize {tier.name!r} needs amount")
        tiers.append(tier)
    _require(sum(t.prize.kind == "jackpot" for t in tiers) <= 1, f"{where}: more than one jackpot tier")
    # Tiers must not overlap, so that each ticket wins at most one tier per draw.
    for i, a in enumerate(tiers):
        for b_ in tiers[i + 1:]:
            if a.main == b_.main:
                _require(a.bonus is not None and b_.bonus is not None and a.bonus != b_.bonus,
                         f"{where}: tiers {a.name!r} and {b_.name!r} overlap")

    version = RuleVersion(
        game_id=game["id"],
        game_name=game["name"],
        currency=game["currency"],
        label=raw.get("label", ""),
        effective_from=raw["effective_from"],
        effective_to=raw.get("effective_to"),
        price_per_line=float(raw["price_per_line"]),
        rounds_per_line=int(raw.get("rounds_per_line", 1)),
        jackpot_shared_across_rounds=bool(raw.get("jackpot_shared_across_rounds", False)),
        main=main,
        bonus=bonus,
        tiers=tuple(tiers),
        source=raw.get("source", ""),
        verified=bool(raw.get("verified", False)),
    )
    _require(version.rounds_per_line >= 1, f"{where}: rounds_per_line must be >= 1")
    return version


def parse_game(data: dict) -> Game:
    versions = tuple(sorted((_parse_version(data, v) for v in data["versions"]), key=lambda v: v.effective_from))
    for a, b in zip(versions, versions[1:]):
        _require(a.effective_to is not None and a.effective_to < b.effective_from,
                 f"{data['id']}: rule versions {a.label!r} and {b.label!r} overlap")
    return Game(id=data["id"], name=data["name"], operator=data.get("operator", ""),
                currency=data["currency"], versions=versions)


def available_games() -> list[str]:
    files = resources.files("lottery.games").iterdir()
    return sorted(f.name.removesuffix(".toml").replace("_", "-") for f in files if f.name.endswith(".toml"))


def load_game(game_id: str) -> Game:
    path = resources.files("lottery.games") / f"{game_id.replace('-', '_')}.toml"
    if not path.is_file():
        raise RulesError(f"Unknown game {game_id!r}; available: {', '.join(available_games())}")
    return parse_game(tomllib.loads(path.read_text(encoding="utf-8")))
