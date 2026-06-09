"""Command-line argument parsing for AlgoAtlas."""

import argparse
import sys


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed arguments namespace.
    """
    # Pre-extract optional positional URL and file args before argparse sees them.
    # This is required because Python's argparse does not allow optional root-level
    # positionals to coexist with subparsers: tokens that don't match a known
    # subcommand are rejected as invalid choices rather than assigned to positionals.
    # Strategy: scan argv for a URL token (starts with 'http') and an optional
    # following file token, strip them from argv, parse the remainder normally,
    # then attach url/file to the resulting namespace.
    _SUBCOMMANDS = {"batch", "search", "status"}
    url = None
    file = None
    argv = sys.argv[1:]
    stripped = []
    idx = 0
    while idx < len(argv):
        token = argv[idx]
        if token.startswith("http") and url is None:
            # Treat as the URL positional
            url = token
            idx += 1
            # Check whether the next token is the file positional
            if (
                idx < len(argv)
                and not argv[idx].startswith("-")
                and argv[idx] not in _SUBCOMMANDS
            ):
                file = argv[idx]
                idx += 1
        else:
            stripped.append(token)
            idx += 1

    parser = argparse.ArgumentParser(
        prog="algo-atlas",
        description="Generate documentation for LeetCode solutions",
    )

    # Create subcommands
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Default run command (no subcommand needed)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview generated documentation without saving to vault",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show raw Claude output, subprocess commands, and scraper responses",
    )
    parser.add_argument(
        "-l",
        "--language",
        default=None,
        help="Language slug for solution (e.g., python3, javascript). Defaults to config setting.",
    )
    parser.add_argument(
        "--partial-save",
        action="store_true",
        help="Save docs to vault even when test cases fail, with a warning",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Skip cache read for this run; still re-caches after a fresh scrape",
    )

    # Status subcommand
    subparsers.add_parser(
        "status",
        help="Show current configuration and runtime status",
    )

    # Search subcommand
    search_parser = subparsers.add_parser(
        "search",
        help="Search problems in vault",
    )
    search_parser.add_argument(
        "query",
        nargs="?",
        default=None,
        help="Search query (problem number or keyword in title)",
    )
    search_parser.add_argument(
        "-t",
        "--topic",
        help="Filter by topic (partial match)",
    )
    search_parser.add_argument(
        "-d",
        "--difficulty",
        choices=["easy", "medium", "hard"],
        help="Filter by difficulty",
    )
    search_parser.add_argument(
        "--list-topics",
        action="store_true",
        help="List all topics in vault",
    )

    # Batch subcommand
    batch_parser = subparsers.add_parser(
        "batch",
        help="Process multiple problems from a batch file",
    )
    batch_parser.add_argument(
        "file",
        help="Path to batch file (.txt or .json)",
    )
    batch_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview generated documentation without saving to vault",
    )
    batch_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show raw Claude output, subprocess commands, and scraper responses",
    )
    batch_parser.add_argument(
        "--skip-verification",
        action="store_true",
        help="Skip solution verification (syntax check and test cases)",
    )
    batch_parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help="Continue processing remaining items if one fails",
    )
    batch_parser.add_argument(
        "--partial-save",
        action="store_true",
        help="Save docs to vault even when test cases fail, with a warning",
    )
    batch_parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Skip cache read for this run; still re-caches after a fresh scrape",
    )
    batch_parser.add_argument(
        "-l",
        "--language",
        default=None,
        help="Language slug for solutions (e.g., python3, javascript). Defaults to config setting.",
    )

    args = parser.parse_args(stripped)

    # Attach the pre-extracted positionals. When the batch subcommand is active,
    # args.file is already set by the batch subparser; do not overwrite it.
    args.url = url
    if args.command != "batch":
        args.file = file

    return args
