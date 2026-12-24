# Development notes

The project specification is in [README.md](README.md). This file tracks how it is being built.

## Setup

```bash
uv sync           # create .venv and install dependencies
uv run pytest     # run the tests
uv run lottery odds --tickets 15 --jackpot 2000000
uv run lottery odds --date 2025-01-01   # rules in force on another date
```

## Layout

| Path | What it is |
|---|---|
| `src/lottery/games/*.toml` | Game rules, one file per game, versioned by effective date |
| `src/lottery/rules.py` | Loads and validates game rules, picks the version for a date |
| `src/lottery/odds.py` | Exact odds (`Fraction`), multi-ticket probabilities, expected value |
| `src/lottery/cli.py` | `lottery` command-line tool |
| `tests/` | Pytest suite |

To add a game, add a TOML file under `src/lottery/games/`. Supported bonus types:
`same_pool` (UK Lotto bonus ball) and `separate_pool` (EuroMillions Lucky Stars, Powerball).

## Iterations

| # | Scope | Status |
|---|---|---|
| 1 | Project setup, versioned game rules, odds and expected-value calculator | Done |
| 2 | Full and reduced wheel generator, exhaustive guarantee checker, benchmark | |
| 3 | Number grouping, syndicate tools, Monte Carlo simulation | |
| 4 | Lottery MCP server | |
| 5 | RAG knowledge base with citations | |
| 6 | Agent, guardrails, FastAPI, evaluations | |

## Open items

- **UK Lotto prize amounts are unverified** (`verified = false` in `uk_lotto.toml`).
  The two-round format (from 7 June 2026) lower-tier prizes come from one secondary
  source. Check both versions against the National Lottery's official game procedures,
  then set `verified = true` and update `source`.
- Probability of *any* prize for several specific lines in one draw depends on how the
  lines overlap; it arrives with the wheel checker in iteration 2.
