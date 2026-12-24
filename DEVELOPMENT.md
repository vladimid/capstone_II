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

# Knowledge base: build once, and again after changing any document
uv run lottery kb build
uv run lottery kb search "What is a 3 if 6 guarantee?"

# AI assistant (these three call Claude, which costs money; see "AI assistant" below)
uv run lottery chat "Number 17 hasn't appeared in 20 draws. Surely it's due?" --show-checks
uv run lottery serve    # HTTP API, documented at http://127.0.0.1:8000/docs
uv run lottery eval     # or: --only draft, --only question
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
| `src/lottery/knowledge.py` | Knowledge base: indexing and cited search |
| `knowledge/` | Documents, source list (`sources.toml`) and further reading (`external.toml`) |
| `src/lottery/server.py` | MCP server: the engine's functions as tools for Claude |
| `src/lottery/agent.py` | AI assistant: Claude calls the tools, drafts are checked, then shown or withheld |
| `src/lottery/guard.py` | Checks a draft against the tool results, without AI |
| `src/lottery/reviewer.py` | Second Claude call that challenges a draft |
| `src/lottery/api.py` | FastAPI service |
| `src/lottery/evals.py`, `evals/` | Evaluation runner and cases |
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
| 5 | RAG knowledge base with citations | Done |
| 6 | Agent, guardrails, FastAPI, evaluations | Done |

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
- `mcp` is pinned below version 2, matching the course's `research` server.

## Knowledge base

- **Set up on a new machine:** download the two PDFs named in `knowledge/sources.toml` into
  `knowledge/pdfs/`, then run `uv run lottery kb build`. Without them the build skips those
  sources and says so. The first build downloads the embedding model (about 80 MB); after
  that everything runs offline, with no API key.
- **Not in git:** the PDFs (licences differ) and the index (`knowledge/.index/`).
- **To add a document:** put the file in `knowledge/`, add it to `sources.toml`, rebuild.
- **Theory and rules are separate collections.** Rules are filtered by effective date.
- **Search** combines embeddings with keyword matching, at most two passages per source.
- **A good match is not an answer.** Similarity cannot tell whether a passage answers the
  question: "Explain Bayes theorem" scores higher than some questions that are covered.
  Only clearly off-topic questions are flagged (`weak_match`). The reviewer checks that answers
  are supported by the passages they cite.
- **Gambling Commission pages** may not be copied without approval, so they are only linked.
- `tokenizers` is pinned below version 1, which breaks ChromaDB 1.5.9.

## AI assistant

- **Credentials:** `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
  Usage is billed to the Claude Console account.
- **Model:** Claude Opus 5.6, which requires 30-day data retention. Set `LOTTERY_MODEL` (chat and
  API) or `--model` to use another. If its safety filter declines a request, the API retries on
  another Claude model (`fallbacks`).
- **Flow:** Claude calls tools and writes a draft; the draft is checked; a failing draft goes back
  for correction at most twice; after that the answer is withheld and only the calculated costs
  are returned. If the review itself fails, the answer is also withheld.
- **Checked by code (`guard.py`):** every percentage, "1 in N", price, large number and line must
  come from a tool result, a passage or the player; cost and average loss must be stated for any
  lines; cited passages must have been retrieved; a few forbidden phrases.
- **Checked by the reviewer:** predictions, uncorrected mistakes, unsupported citations, pressure to
  spend. It also lists each guarantee claimed, but `guard.proves` decides from the tool results.
- **Limits:** the code matches figures, not their meaning, so a real figure used for the wrong thing
  depends on the reviewer. Small plain counts such as "15 lines" are not checked by code.
- **History only grows.** The Claude API rejects a conversation whose earlier messages were edited.
  A withheld answer is dropped together with its question.
- **API:** every route except `/health` needs `Authorization: Bearer <LOTTERY_API_TOKEN>`; without
  that variable `lottery serve` creates a token for the run. It listens on this computer only.
  Conversations are kept in memory (at most 100) and lost on restart. There are no user accounts or
  rate limits, so add both before putting it on the internet.
- **Evaluations:** `evals/drafts.toml` tests the checks with prepared good and bad answers;
  `evals/questions.toml` tests the whole assistant. The part that needs no AI runs in pytest.
  Answers vary between runs, so repeat the evaluation after changing a prompt.

## Open items

- The evaluation cases were written by the author of the prompts. Add real questions from other people.

- **Current UK Lotto rules are verified** against the official Game Procedures, Edition 22.
  Check for a newer edition from time to time. The 2015-2026 prize amounts are still unverified.
- Average returns ignore Must Be Won draws (match 2 pays £5) and prize capping.
- No historical draw data is included. Add a CSV file (see MCP server above); the operator's
  export for the two-round format has not been tested against the loader.
- The simulation covers same-pool bonus games only, not EuroMillions-style games.
- The retrieval questions were written by the author of the notes. Add real questions from
  other people to `tests/retrieval_questions.toml`.
