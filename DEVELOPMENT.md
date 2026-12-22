# Development notes

The project specification is in [README.md](README.md). This file tracks how it is being built.

## Setup

```bash
uv sync           # create .venv and install dependencies
uv run pytest     # run the tests
uv run lottery odds --tickets 15 --jackpot 2000000
uv run lottery odds --date 2025-01-01   # rules in force on another date
uv run lottery wheel 3 7 12 18 23 29 34 41 47 55 --budget 30
uv run lottery benchmark 3 7 12 18 23 29 34 41 47 55 --budget 30

# Save a wheel, then use it with the other commands
uv run lottery wheel 3 7 12 18 23 29 34 41 47 55 --budget 30 --save wheel.txt
uv run lottery groups --file wheel.txt
uv run lottery syndicate --file wheel.txt --member Ana:2 --member Ben --prize 1000
uv run lottery simulate --file wheel.txt --entries 100000
```

## Layout

| Path | What it is |
|---|---|
| `src/lottery/games/*.toml` | Game rules, one file per game, versioned by effective date |
| `src/lottery/rules.py` | Loads and validates game rules, picks the version for a date |
| `src/lottery/odds.py` | Exact odds (`Fraction`), multi-ticket probabilities, expected value |
| `src/lottery/coverage.py` | Exhaustive guarantee checker and exact odds for a set of lines |
| `src/lottery/wheels.py` | Full, greedy and optimised (OR-Tools CP-SAT) wheel generators |
| `src/lottery/benchmark.py` | Compares strategies with random lines |
| `src/lottery/groups.py` | Odd/even, low/high, runs, overlap, past frequency (descriptive only) |
| `src/lottery/syndicate.py` | Shares lines, costs and prizes to the penny; compares with playing alone |
| `src/lottery/simulate.py` | Random-draw simulation, compared with the exact odds |
| `src/lottery/history.py` | Reads historical draws from a CSV file you supply |
| `src/lottery/server.py` | MCP server: the engine's functions as tools for Claude |
| `src/lottery/cli.py` | `lottery` command-line tool |
| `tests/` | Pytest suite |

To add a game, add a TOML file under `src/lottery/games/`. Supported bonus types:
`same_pool` (UK Lotto bonus ball) and `separate_pool` (EuroMillions Lucky Stars, Powerball).

## Iterations

| # | Scope | Status |
|---|---|---|
| 1 | Project setup, versioned game rules, odds and expected-value calculator | Done |
| 2 | Full and reduced wheel generator, exhaustive guarantee checker, benchmark | Done |
| 3 | Number grouping, syndicate tools, Monte Carlo simulation | Done |
| 4 | Lottery MCP server | Done |
| 5 | RAG knowledge base with citations | |
| 6 | Agent, guardrails, FastAPI, evaluations | |

## Wheel design notes

- "3 if 4" means: when 4 of your numbers are drawn, some line matches at least 3.
- Only `coverage.py` may state a guarantee. It shares no code with the generators.
- Generators stop once the target is covered, even if the budget allows more lines.
- "Proven optimal" appears only when the solver finished its proof. With a time limit it
  may return a good wheel without proof, and results can then vary between runs.
- Selections are limited to 20 numbers. The optimiser refuses large problems; use greedy.

## MCP server

`uv run lottery-mcp` serves the tools over stdio. To use them in the Claude desktop app, add
this under `mcpServers` in `claude_desktop_config.json`, then quit and reopen the app:

```json
"lottery": {
  "command": "uv",
  "args": ["--directory", "/Users/vlada/sandbox/ai_self_paced/capstone_II", "run", "lottery-mcp"]
}
```

- Tools only wrap the engine and return exact results with caveats. Limits keep replies short
  and quick: 100 lines shown, 100 lines built when no budget is given.
- `get_historical_draws` needs `data/draws/uk_lotto.csv` with columns `DrawDate`,
  `Ball 1` to `Ball 6`, and optionally `Bonus Ball` and `Round` (1 or 2 since June 2026).
  Rows are checked against the rules of their date.
- `search_external_sources` arrives with the knowledge base in iteration 5.
- `mcp` is pinned below version 2, matching the course's `research` server.

## Open items

- **UK Lotto prize amounts are unverified** (`verified = false` in `uk_lotto.toml`).
  The two-round format (from 7 June 2026) lower-tier prizes come from one secondary
  source. Check both versions against the National Lottery's official game procedures,
  then set `verified = true` and update `source`.
- No historical draw data is included. Add a CSV file (see MCP server above); the operator's
  export for the two-round format has not been tested against the loader.
- The simulation covers same-pool bonus games only, not EuroMillions-style games.
