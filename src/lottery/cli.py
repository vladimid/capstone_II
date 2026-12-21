"""Command-line access to the odds engine: ``uv run lottery odds --help``."""

from __future__ import annotations

import argparse
from datetime import date

from lottery.odds import compare_same_draw_vs_separate_draws, expected_value, odds_report
from lottery.rules import available_games, load_game


def _one_in(p) -> str:
    return f"1 in {float(1 / p):,.1f}" if p else "never"


def cmd_odds(args: argparse.Namespace) -> None:
    game = load_game(args.game)
    r = game.rules_on(args.date)
    report = odds_report(r)
    cur = r.currency

    print(f"{r.game_name} — {r.label} (effective {r.effective_from}"
          f"{' to ' + str(r.effective_to) if r.effective_to else ''})")
    print(f"{r.main.picks} from {r.main.pool}, {cur} {r.price_per_line:.2f} per line, "
          f"{r.rounds_per_line} round(s) per line")
    if not r.verified:
        print(f"! Rules not yet verified against official sources: {r.source}")
    print()
    print(f"{'Tier':<22}{'Odds per round':>22}{'Prize':>16}")
    for t in report.tiers:
        if t.prize_kind == "fixed":
            prize = f"{cur} {t.prize_amount:,.0f}"
        else:
            prize = t.prize_kind.replace("_", " ")
        print(f"{t.name:<22}{_one_in(t.probability):>22}{prize:>16}")
    print()
    print(f"Any prize:  {_one_in(report.any_prize_per_round)} per round, "
          f"{_one_in(report.any_prize_per_line)} per line")
    print(f"Jackpot:    {_one_in(report.jackpot_per_round)} per round, "
          f"{_one_in(report.jackpot_per_line)} per line")

    if args.tickets:
        c = compare_same_draw_vs_separate_draws(r, args.tickets)
        print()
        print(f"{c.tickets} tickets cost {cur} {c.cost:,.2f} (one round each):")
        print(f"  all in one draw (distinct lines): jackpot {_one_in(c.jackpot_same_draw)}")
        print(f"  one line in each of {c.tickets} draws:  jackpot {_one_in(c.jackpot_separate_draws)}")

    ev = expected_value(r, args.jackpot)
    print()
    print(f"Expected return per line: {cur} {float(ev.expected_return):.2f} of {float(ev.price):.2f} "
          f"(expected loss {cur} {float(ev.expected_loss):.2f}, {ev.return_to_player:.0%} returned)")
    for note in ev.notes:
        print(f"  - {note}")
    print()
    print("No choice of numbers changes these odds: every combination is equally likely.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lottery", description="Lottery maths engine")
    sub = parser.add_subparsers(dest="command", required=True)

    odds = sub.add_parser("odds", help="Show odds and expected value for a game")
    odds.add_argument("game", nargs="?", default="uk-lotto", choices=available_games())
    odds.add_argument("--date", type=date.fromisoformat, default=None,
                      help="Use the rules in force on this date (YYYY-MM-DD); default today")
    odds.add_argument("--tickets", type=int, help="Compare N lines in one draw vs one line in N draws")
    odds.add_argument("--jackpot", type=float, help="Estimated jackpot for a sole winner, to include in EV")
    odds.set_defaults(func=cmd_odds)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
