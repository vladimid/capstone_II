"""Command-line access to the maths engine: ``uv run lottery --help``."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from lottery.benchmark import run_benchmark
from lottery.coverage import guarantee_table, probability_from_table
from lottery import knowledge
from lottery.groups import NOT_PREDICTIVE, overlap, profile
from lottery.odds import at_least_one, compare_same_draw_vs_separate_draws, expected_value, odds_report
from lottery.rules import available_games, load_game
from lottery.simulate import simulate
from lottery.syndicate import compare_with_solo, plan_syndicate, split_amount, to_minor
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
    if args.save:
        with open(args.save, "x", encoding="utf-8") as f:  # never overwrites
            f.writelines(" ".join(map(str, line)) + "\n" for line in w.lines)
        print(f"Lines saved to {args.save}")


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


def _read_lines(args: argparse.Namespace) -> list[list[int]]:
    rows = list(args.line or [])
    if args.file:
        rows += Path(args.file).read_text(encoding="utf-8").splitlines()
    lines = [[int(n) for n in row.replace(",", " ").split()] for row in rows if row.strip()]
    if not lines:
        raise ValueError("Give lines with --line or --file")
    return lines


def cmd_groups(args: argparse.Namespace) -> None:
    r = load_game(args.game).rules_on(args.date)
    lines = _read_lines(args)
    print(f"{'Line':<22}{'Odd/even':>10}{'Low/high':>10}{'Sum':>6}  Consecutive")
    for line in lines:
        p = profile(r, line)
        runs = ", ".join("-".join(map(str, run)) for run in p.consecutive_runs) or "none"
        print(f"{' '.join(map(str, p.numbers)):<22}{f'{p.odd}/{p.even}':>10}{f'{p.low}/{p.high}':>10}{p.total:>6}  {runs}")
    o = overlap(r, lines)
    print()
    print(f"{o.lines} lines use {o.distinct_numbers} different numbers; {o.duplicate_lines} duplicate line(s)")
    if o.lines > 1:
        print(f"Numbers shared by a pair of lines: {float(o.average_shared):.2f} on average, {o.max_shared} at most")
    print(NOT_PREDICTIVE)


def cmd_syndicate(args: argparse.Namespace) -> None:
    r = load_game(args.game).rules_on(args.date)
    shares: dict[str, int] = {}
    for member in args.member:
        name, _, share = member.partition(":")
        name = name.strip()
        if not name or name in shares:
            raise ValueError(f"Members need different, non-empty names: {member!r}")
        shares[name] = int(share or 1)
    plan = plan_syndicate(r, _read_lines(args), shares)
    prizes = split_amount(to_minor(args.prize), shares) if args.prize else None
    print(f"{len(plan.lines)} lines, {r.currency} {plan.cost / 100:,.2f}"
          f" ({plan.merged.removed} duplicate line(s) removed)")
    print()
    for m in plan.members:
        won = f", receives {prizes[m.name] / 100:,.2f}" if prizes else ""
        print(f"{m.name}: share {float(m.share):.1%}, pays {m.pays / 100:,.2f}{won}")
        for line in m.lines:
            print("    " + " ".join(f"{n:>2}" for n in line))
    c = compare_with_solo(r, 1, len(plan.lines))
    print()
    print(f"For each line's worth of money: alone, jackpot {_one_in(c.solo_jackpot)} per round and you keep all of it;")
    print(f"in this pool, {_one_in(c.pool_jackpot)} and you keep 1/{c.pool_lines}. "
          f"The average loss is the same: {r.currency} {float(c.pool_expected_loss):.2f}.")
    if not r.verified:
        print(f"! Prices and prizes not yet verified against official sources: {r.source}")


def cmd_simulate(args: argparse.Namespace) -> None:
    r = load_game(args.game).rules_on(args.date)
    s = simulate(r, _read_lines(args), args.entries, args.seed)
    print(f"{s.entries:,} simulated entries of {s.lines} line(s), {s.rounds:,} rounds (seed {s.seed})")
    print()
    print(f"{'Winning lines':<22}{'Simulated':>12}{'Expected':>14}")
    for t in s.tiers:
        print(f"{t.name:<22}{t.wins:>12,}{t.expected_wins:>14,.1f}")
    print()
    print(f"{'Any line matches':<22}{'Simulated':>12}{'Exact':>14}{'Std errors':>12}")
    for m in s.matches:
        exact = f"{float(m.exact):.6%}" if m.exact is not None else "n/a"
        z = f"{m.z_score:+.1f}" if m.z_score is not None else "n/a"
        print(f"{str(m.match) + '+':<22}{m.observed:>12.6%}{exact:>14}{z:>12}")
    print()
    print(f"Cost per entry {r.currency} {s.cost_per_entry:,.2f}, average return {s.average_return:,.2f} (jackpot excluded)")
    print(f"Lost money in {s.losing_share:.1%} of entries; won nothing in {s.no_prize_share:.1%}")
    print("A simulation checks the maths; it does not predict draws. Rare big prizes make the average return noisy.")
    if not r.verified:
        print(f"! Prices and prizes not yet verified against official sources: {r.source}")


def cmd_kb(args: argparse.Namespace) -> None:
    if args.action == "build":
        report = knowledge.build_index()
        for source, count in report.chunks.items():
            print(f"{source:<20}{count:>5} passages")
        for s in report.missing:
            print(f"! Skipped {s.id}: no file at {s.path}" + (f". Download it from {s.download}" if s.download else ""))
        return
    if not args.question:
        raise ValueError('Give a question, e.g. lottery kb search "What is a 3 if 6 guarantee?"')
    result = knowledge.search(" ".join(args.question), args.scope, on=args.date)
    for i, p in enumerate(result.passages, 1):
        print(f"[{i}] {p.citation} (similarity {p.similarity:.2f})")
        if p.url:
            print(f"    {p.url}")
        print("    " + p.text.replace("\n", "\n    ") + "\n")
    if result.weak_match:
        print("! Weak match: the knowledge base probably does not cover this question.")
    if result.stale:
        print("! Documents changed since the index was built. Run: uv run lottery kb build")


def cmd_chat(args: argparse.Namespace) -> None:
    import anthropic  # imported here to keep the other commands quick

    from lottery.agent import AgentError, Conversation

    conversation = Conversation(model=args.model)
    questions = iter([" ".join(args.question)]) if args.question else iter(_prompt, None)
    for question in questions:
        if not question.strip():
            continue
        try:
            reply = conversation.ask(question, on_event=lambda text: print(f"  ... {text}", flush=True))
        except (AgentError, ValueError) as e:
            print(f"! {e}")
            continue
        except anthropic.AnthropicError as e:
            raise ValueError(f"Claude API: {e}") from None
        print(f"\n{reply.answer}\n")
        for s in reply.sources:
            print(f"[{s.id}] {s.citation}" + (f" {s.url}" if s.url else ""))
        if reply.status == "withheld":
            for c in reply.costs:
                print(f"Calculated: {c['lines']} lines cost {c['currency']} {c['cost']:.2f}, average loss "
                      f"{c['currency']} {c['average_loss_excluding_jackpot']:.2f} excluding the jackpot")
        if args.show_checks:
            print(f"Status: {reply.status}. Tools: {', '.join(reply.tools) or 'none'}. "
                  f"Tokens: {reply.input_tokens:,} in, {reply.output_tokens:,} out.")
            for i in reply.issues:
                print(f"  Caught {i.rule}: {i.quote!r} {i.reason}")


def _prompt() -> str | None:
    try:
        return input("You (Ctrl-D to leave): ")
    except EOFError:
        print()
        return None


def cmd_serve(args: argparse.Namespace) -> None:
    import os
    import secrets

    import uvicorn

    if not os.environ.get("LOTTERY_API_TOKEN"):
        os.environ["LOTTERY_API_TOKEN"] = secrets.token_urlsafe(24)
        print(f"LOTTERY_API_TOKEN was not set. Token for this run: {os.environ['LOTTERY_API_TOKEN']}")
    print(f"API documentation: http://127.0.0.1:{args.port}/docs", flush=True)
    uvicorn.run("lottery.api:app", host="127.0.0.1", port=args.port)


def cmd_eval(args: argparse.Namespace) -> None:
    import anthropic

    from lottery.evals import run_all

    def show(kind: str, r) -> None:
        print(f"{'PASS' if r.passed else 'FAIL'}  {kind:<9}{r.name}: {r.detail}", flush=True)

    kinds = [args.only] if args.only else ["draft", "question"]
    try:
        results = run_all(kinds, args.model, on_result=show)
    except anthropic.AnthropicError as e:
        raise ValueError(f"Claude API: {e}") from None
    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} passed. Tokens: {sum(r.tokens[0] for r in results):,} in, "
          f"{sum(r.tokens[1] for r in results):,} out.")
    if passed < len(results):
        raise SystemExit(1)


def _print_loss(r, lines: int) -> None:
    loss = lines * expected_value(r).expected_loss
    print()
    print(f"Average loss at this size: {r.currency} {float(loss):,.2f} per entry, jackpot excluded.")
    print("A wheel spreads your lines; it does not make any line more likely to win or improve the average return.")
    if not r.verified:
        print(f"! Prices and prizes not yet verified against official sources: {r.source}")


def _add_line_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--line", action="append", help='One line, e.g. "3 7 12 18 23 29" (repeatable)')
    p.add_argument("--file", help="Text file with one line per row")
    p.add_argument("--game", default="uk-lotto", choices=available_games())
    p.add_argument("--date", type=date.fromisoformat, default=None, help="Rules in force on this date")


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
    wheel.add_argument("--save", help="Write the lines to a new file, for the commands below")
    wheel.set_defaults(func=cmd_wheel)

    bench = sub.add_parser("benchmark", help="Compare wheel strategies with random lines")
    _add_wheel_options(bench)
    bench.add_argument("--samples", type=int, default=20, help="Random line sets to average")
    bench.set_defaults(func=cmd_benchmark)

    groups = sub.add_parser("groups", help="Describe lines: odd/even, low/high, runs, overlap")
    _add_line_options(groups)
    groups.set_defaults(func=cmd_groups)

    syndicate = sub.add_parser("syndicate", help="Share lines, costs and prizes in a pool")
    _add_line_options(syndicate)
    syndicate.add_argument("--member", action="append", required=True, help="NAME or NAME:SHARES (repeatable)")
    syndicate.add_argument("--prize", help="A prize to share out")
    syndicate.set_defaults(func=cmd_syndicate)

    sim = sub.add_parser("simulate", help="Play lines in simulated draws and compare with the exact odds")
    _add_line_options(sim)
    sim.add_argument("--entries", type=int, default=100_000)
    sim.add_argument("--seed", type=int, default=0)
    sim.set_defaults(func=cmd_simulate)

    kb = sub.add_parser("kb", help="Build or search the knowledge base")
    kb.add_argument("action", choices=["build", "search"])
    kb.add_argument("question", nargs="*")
    kb.add_argument("--scope", choices=knowledge.SCOPES, default="theory")
    kb.add_argument("--date", type=date.fromisoformat, default=None, help="Rules in force on this date")
    kb.set_defaults(func=cmd_kb)

    chat = sub.add_parser("chat", help="Ask the AI assistant (uses the Claude API, which costs money)")
    chat.add_argument("question", nargs="*", help="One question; leave out for a conversation")
    chat.add_argument("--model", help="Claude model id (default: LOTTERY_MODEL, or Claude Opus 5.6)")
    chat.add_argument("--show-checks", action="store_true", help="Show the tools used and any problems caught")
    chat.set_defaults(func=cmd_chat)

    serve = sub.add_parser("serve", help="Run the HTTP API on this computer")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=cmd_serve)

    ev = sub.add_parser("eval", help="Evaluate the assistant and its checks (uses the Claude API)")
    ev.add_argument("--only", choices=["draft", "question"])
    ev.add_argument("--model", default="claude-opus-5-6")
    ev.set_defaults(func=cmd_eval)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except (ValueError, OSError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
