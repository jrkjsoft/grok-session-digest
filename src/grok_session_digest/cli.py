"""Command-line interface for grok-digest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from grok_session_digest import __version__
from grok_session_digest.digest import generate_digest
from grok_session_digest.export import export_sessions
from grok_session_digest.grok_client import DEFAULT_BASE_URL, GrokAPIError
from grok_session_digest.search import format_hits, search_sessions
from grok_session_digest.timeutil import resolve_timezone


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grok-digest",
        description=(
            "Back up, convert, search, and summarize Claude Code and Codex CLI "
            "session logs. Digests are generated with the xAI Grok API."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    export_p = sub.add_parser("export", help="Convert session logs to Markdown")
    _add_input_args(export_p)
    export_p.add_argument(
        "-o",
        "--output",
        default="grok-digest-export",
        help="Output directory (default: grok-digest-export)",
    )
    _add_tz_arg(export_p)
    export_p.set_defaults(func=cmd_export)

    search_p = sub.add_parser("search", help="Search session logs or exported Markdown")
    search_p.add_argument("query", help="Keyword or regular expression")
    _add_input_args(search_p)
    search_p.add_argument("--project", help="Filter by project name (substring)")
    search_p.add_argument("--limit", type=int, default=20, help="Maximum hits (default: 20)")
    search_p.add_argument(
        "--regex",
        action="store_true",
        help="Treat QUERY as a regular expression",
    )
    search_p.add_argument(
        "--case-sensitive",
        action="store_true",
        help="Match case exactly",
    )
    _add_tz_arg(search_p)
    search_p.set_defaults(func=cmd_search)

    digest_p = sub.add_parser("digest", help="Generate a Grok technical digest")
    digest_p.add_argument("path", help="Session .jsonl file or directory")
    digest_p.add_argument("-o", "--output", help="Write the digest to this file")
    digest_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the constructed prompt and size estimates without calling the API",
    )
    digest_p.add_argument(
        "--model",
        help="Grok model name (default: GROK_MODEL or grok-4)",
    )
    digest_p.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"API base URL (default: {DEFAULT_BASE_URL})",
    )
    _add_tz_arg(digest_p)
    digest_p.set_defaults(func=cmd_digest)

    return parser


def _add_input_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-i",
        "--input",
        help="Session file or directory (default: ~/.claude/projects and ~/.codex/sessions)",
    )
    parser.add_argument(
        "--source",
        choices=("all", "claude", "codex"),
        default="all",
        help="Restrict discovery to one assistant (default: all)",
    )


def _add_tz_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--tz",
        default="local",
        help="Timezone for timestamps: local, UTC, UTC+8, +08:00, or an IANA name (default: local)",
    )


def cmd_export(args: argparse.Namespace) -> int:
    resolve_timezone(args.tz)
    input_path = Path(args.input) if args.input else None
    written = export_sessions(
        input_path=input_path,
        output_dir=Path(args.output),
        tz_spec=args.tz,
        source=args.source,
    )
    session_files = [path for path in written if path.name != "INDEX.md"]
    print(f"Exported {len(session_files)} session(s) to {args.output}")
    print(f"Index: {Path(args.output) / 'INDEX.md'}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    resolve_timezone(args.tz)
    input_path = Path(args.input) if args.input else None
    hits = search_sessions(
        args.query,
        input_path=input_path,
        project=args.project,
        limit=args.limit,
        regex=args.regex,
        source=args.source,
        tz_spec=args.tz,
        ignore_case=not args.case_sensitive,
    )
    sys.stdout.write(format_hits(hits, args.tz))
    return 0 if hits else 1


def cmd_digest(args: argparse.Namespace) -> int:
    resolve_timezone(args.tz)
    output = Path(args.output) if args.output else None
    result = generate_digest(
        Path(args.path),
        output=output,
        dry_run=args.dry_run,
        model=args.model,
        base_url=args.base_url,
        tz_spec=args.tz,
    )
    sys.stdout.write(result)
    if output is not None:
        print(f"Wrote {output}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BrokenPipeError:
        return 0
    except (FileNotFoundError, ValueError, GrokAPIError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
