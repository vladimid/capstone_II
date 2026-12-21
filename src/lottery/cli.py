"""Command-line access to the maths engine: ``uv run lottery --help``."""

from __future__ import annotations

import argparse
from datetime import date

from lottery.benchmark import run_benchmark
from lottery.coverage import guarantee_table, probability_from_table
from lottery.odds import at_least_one, compare_same_draw_vs_separate_draws, expected_value, odds_report
from lottery.rules import available_games, load_game
from lottery.wheels import build_wheel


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


def cmd_wheel(args: argparse.Namespace) -> None:
    r = load_game(args.game).rules_on(args.date)
    w = build_wheel(r, args.numbers, args.match, args.if_drawn, method=args.method, budget=args.budget,
                    max_lines=args.max_lines, seed=args.seed, time_limit=args.time_limit)
    print(f"{r.game_name} — {w.method} wheel on {len(w.selection)} numbers: {' '.join(map(str, w.selection))}")
    print(f"{len(w.lines)} lines, {r.currency} {float(w.cost):,.2f}"
          f"{' (proven optimal for this request)' if w.proven_optimal else ''}")
    print()
    for i, line in enumerate(w.lines, 1):
        print(f"  {i:>3}.  " + " ".join(f"{n:>2}" for n in line))
    print()
    c = w.check
    if c.holds:
        print(f"GUARANTEED, all {c.total:,} cases checked: if {c.if_drawn} of your numbers are drawn, "
              f"at least one line matches {c.match} or more.")
    else:
        print(f"NOT guaranteed: \"{c.label}\" holds in {c.covered:,} of {c.total:,} cases ({float(c.coverage):.1%}).")
        print(f"  Example that fails: {' '.join(map(str, c.counterexample))}")

    table = guarantee_table(r, w.selection, w.lines, min_match=1)
    print()
    print("Best guaranteed match, by how many of your numbers are drawn:")
    for m in range(1, r.main.drawn + 1):
        best = max((x.match for x in table if x.if_drawn == m and x.holds), default=0)
        print(f"  {m} drawn: {'at least ' + str(best) if best else 'nothing'}")
    print()
    print("Chance that at least one line matches:")
    for t in range(2, r.main.drawn + 1):
        p = probability_from_table(r, len(w.selection), table, t)
        print(f"  {t}+: {_one_in(p)} per round, {_one_in(at_least_one(p, r.rounds_per_line))} per draw entry")
    _print_loss(r, len(w.lines))


def cmd_benchmark(args: argparse.Namespace) -> None:
    r = load_game(args.game).rules_on(args.date)
    b = run_benchmark(r, args.numbers, args.match, args.if_drawn, budget=args.budget, max_lines=args.max_lines,
                      samples=args.samples, seed=args.seed, time_limit=args.time_limit)
    print(f"{r.game_name} — target \"{b.match} if {b.if_drawn}\" on {len(b.selection)} numbers")
    print()
    print(f"{'Strategy':<22}{'Lines':>7}{'Cost':>10}{'Coverage':>10}{'Guaranteed':>12}"
          f"{f'P({b.match}+)/round':>16}{'Exp. loss*':>12}")
    for row in b.rows:
        print(f"{row.strategy:<22}{row.lines:>7}{float(row.cost):>10,.2f}{float(row.coverage):>10.1%}"
              f"{'yes' if row.guaranteed else 'no':>12}{_one_in(row.p_match):>16}{float(row.expected_loss):>12,.2f}"
              f"{'  proven optimal' if row.proven_optimal else ''}")
    for reason in b.skipped:
        print(f"  skipped {reason}")
    print()
    print(f"* {r.currency}, average over many draws, jackpot excluded. It depends only on how many lines you buy.")
    if not r.verified:
        print(f"! Prices and prizes not yet verified against official sources: {r.source}")


def _print_loss(r, lines: int) -> None:
    loss = lines * expected_value(r).expected_loss
    print()
    print(f"Average loss at this size: {r.currency} {float(loss):,.2f} per entry, jackpot excluded.")
    print("A wheel spreads your lines; it does not make any line more likely to win or improve the average return.")
    if not r.verified:
        print(f"! Prices and prizes not yet verified against official sources: {r.source}")


def _add_wheel_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("numbers", nargs="+", type=int, help="Your selected numbers")
    p.add_argument("--game", default="uk-lotto", choices=available_games())
    p.add_argument("--date", type=date.fromisoformat, default=None, help="Rules in force on this date")
    p.add_argument("--match", type=int, default=3, help="Aim for a line matching this many... (default 3)")
    p.add_argument("--if-drawn", type=int, default=3, help="...when this many of your numbers are drawn (default 3)")
    p.add_argument("--budget", help="Most you want to spend")
    p.add_argument("--max-lines", type=int, help="Most lines you want to buy")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--time-limit", type=float, default=10.0, help="Optimiser time limit in seconds")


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

    wheel = sub.add_parser("wheel", help="Build a wheel and check its guarantee")
    _add_wheel_options(wheel)
    wheel.add_argument("--method", choices=["greedy", "optimised", "full"], default="greedy")
    wheel.set_defaults(func=cmd_wheel)

    bench = sub.add_parser("benchmark", help="Compare wheel strategies with random lines")
    _add_wheel_options(bench)
    bench.add_argument("--samples", type=int, default=20, help="Random line sets to average")
    bench.set_defaults(func=cmd_benchmark)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except ValueError as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
