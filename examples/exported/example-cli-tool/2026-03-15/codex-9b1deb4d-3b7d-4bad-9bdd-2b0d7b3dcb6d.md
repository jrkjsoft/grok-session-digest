# Add a --json flag to the status command so CI can parse the result.

- Source: Codex CLI
- Project: `example-cli-tool`
- Session: `9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d`
- Started: 2026-03-15 18:22:00 UTC+8
- Ended: 2026-03-15 18:22:21 UTC+8
- Working directory: `/home/dev/example-cli-tool`
- Model: `gpt-5.2-codex`
- Origin file: `examples/codex/2026/03/15/rollout-2026-03-15T10-22-00-9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d.jsonl`

## User · 2026-03-15 18:22:03 UTC+8

Add a --json flag to the status command so CI can parse the result.

## Assistant · 2026-03-15 18:22:07 UTC+8

I'll inspect the CLI entrypoint and the status printer, then add a `--json` flag.

## Assistant · 2026-03-15 18:22:08 UTC+8

**Tool:** `exec_command` — `sed -n '1,80p' src/cli.py`

```
import argparse


def build_parser():
    parser = argparse.ArgumentParser(prog="example-cli")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("status", help="Show tool status")
    return parser
```

## Assistant · 2026-03-15 18:22:12 UTC+8

**Tool:** `apply_patch` — `src/cli.py`

```
Success. Updated src/cli.py and src/status.py.
```

## Assistant · 2026-03-15 18:22:16 UTC+8

**Tool:** `exec_command` — `python -m example_cli status --json`

```
{"ok": true, "version": "0.3.0", "checks": ["config", "workspace"]}
```

## Assistant · 2026-03-15 18:22:20 UTC+8

`example-cli status --json` now prints a machine-readable object with `ok`, `version`, and `checks`. Human-readable output is unchanged when `--json` is omitted.
