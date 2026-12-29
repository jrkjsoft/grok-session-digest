# grok-session-digest

`grok-session-digest` backs up, converts, searches, and summarizes local AI coding assistant conversation logs. It reads Claude Code and OpenAI Codex CLI `.jsonl` sessions, writes clean Markdown grouped by project and date, and can call the xAI Grok API to produce a structured technical digest.

The runtime uses the Python 3.10+ standard library only.

## Features

- **Export** Claude Code (`~/.claude/projects/*/*.jsonl`) and Codex CLI (`~/.codex/sessions/**/*.jsonl`) logs to Markdown
- Strip `<system-reminder>` tags, slash-command XML, and other harness noise
- Localize timestamps with `--tz` (`local`, `UTC`, `UTC+8`, offsets, or IANA names)
- Summarize tool calls and collapse long tool output into `<details>` blocks
- Generate an `INDEX.md` of exported sessions
- **Search** raw JSONL or exported Markdown by keyword or regex, with `--project` and `--limit`
- **Digest** a session with Grok (`grok-4` by default) into Executive Summary, Key Technical Decisions, Commands/Files Touched, Open Action Items, and Tags
- `--dry-run` prints the constructed prompt plus character and approximate token counts without a network call

## Installation

```bash
pip install -e .
```

Or run from a checkout without installing:

```bash
PYTHONPATH=src python -m grok_session_digest --help
```

## Quickstart

Export the sample fixtures in this repository:

```bash
grok-digest export --input examples --output grok-digest-export --tz UTC+8
```

Search those sessions:

```bash
grok-digest search "health" --input examples --project example-todo-api --limit 5
grok-digest search "GET /health|--json" --input examples --regex
```

Inspect the Grok prompt without calling the API:

```bash
grok-digest digest examples/claude/-home-dev-example-todo-api/7c9e6679-7425-40de-944b-e07fc1f90ae7.jsonl --dry-run --tz UTC+8
```

On a machine with real assistant logs, omit `--input` to scan the default Claude Code and Codex directories.

## Grok API setup

Digest generation needs an xAI API key:

```bash
export XAI_API_KEY="your_api_key"
# optional
export GROK_MODEL="grok-4"
```

Then write a digest:

```bash
grok-digest digest path/to/session.jsonl --output digest.md
grok-digest digest grok-digest-export --output combined-digest.md --model grok-4
```

`--base-url` defaults to `https://api.x.ai/v1` and posts to `/chat/completions`.

## Example output

Exported Markdown (abbreviated):

```markdown
# Add a health check endpoint

- Source: Claude Code
- Project: `example-todo-api`
- Started: 2026-03-15 10:22:01 UTC+8

## User · 2026-03-15 10:22:01 UTC+8

Please add a GET /health endpoint that returns {"status":"ok"} and a unit test for it.

## Assistant · 2026-03-15 10:22:04 UTC+8

I'll inspect the app entrypoint, then add a `/health` route and a focused unit test.

**Tool:** `Read` — `/home/dev/example-todo-api/src/app.py`
```

A full sample digest is in [`examples/digest/sample-digest.md`](examples/digest/sample-digest.md). Sample exported Markdown lives under [`examples/exported/`](examples/exported/).

## Project structure

```
grok-session-digest/
├── src/grok_session_digest/   # package and CLI implementation
│   ├── cli.py                 # grok-digest entry point
│   ├── parsers/               # Claude Code and Codex JSONL parsers
│   ├── export.py              # Markdown export + INDEX.md
│   ├── search.py              # keyword / regex search
│   └── digest.py              # Grok prompt + API digest
├── examples/                  # anonymized fixtures and sample output
├── tests/                     # unittest suite (also pytest-compatible)
├── pyproject.toml
├── LICENSE
└── README.md
```

## Tests

```bash
python -m unittest discover -s tests -v
pytest
```

## License

MIT License. Copyright 2026 smith wang. See [LICENSE](LICENSE).
