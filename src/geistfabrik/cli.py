"""GeistFabrik command-line interface.

This module provides the main CLI entry point for GeistFabrik. It uses the
Command pattern to dispatch to individual command classes in the commands/
package.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from importlib import import_module
from typing import TYPE_CHECKING

from .config import (
    MAX_GEIST_TIMEOUT,
    MAX_SESSION_SUGGESTIONS,
    MIN_GEIST_TIMEOUT,
    MIN_SESSION_SUGGESTIONS,
)
from .default_geists import TOTAL_GEIST_COUNT

if TYPE_CHECKING:
    from .commands import BaseCommand


def bounded_int(name: str, minimum: int, maximum: int) -> Callable[[str], int]:
    """Return an argparse integer converter enforcing an inclusive range."""

    def convert(raw: str) -> int:
        try:
            value = int(raw)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{name} must be an integer") from exc
        if not minimum <= value <= maximum:
            raise argparse.ArgumentTypeError(f"{name} must be between {minimum} and {maximum}")
        return value

    return convert


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI.

    Returns:
        Configured ArgumentParser
    """
    parser = argparse.ArgumentParser(
        prog="geistfabrik",
        description="A divergence engine for Obsidian vaults",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Examples:
  # Lifecycle: Setup -> Preview -> Write
  geistfabrik init ~/my-vault          # [1] Initialise ({TOTAL_GEIST_COUNT} geists bundled)
  geistfabrik invoke ~/my-vault        # [2] Preview suggestions
  geistfabrik invoke ~/my-vault --write  # [3] Write to journal

  # Advanced usage
  geistfabrik invoke ~/my-vault --geist what_if  # Run specific geist
  geistfabrik invoke ~/my-vault --full          # All filtered suggestions
  geistfabrik invoke ~/my-vault --date 2025-01-15  # Replay session
  geistfabrik test my_geist ~/my-vault          # Test geist during development
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Init command
    _add_init_parser(subparsers)

    # Invoke command
    _add_invoke_parser(subparsers)

    # Test command
    _add_test_parser(subparsers)

    # Test-all command
    _add_test_all_parser(subparsers)

    # Stats command
    _add_stats_parser(subparsers)

    # Validate command
    _add_validate_parser(subparsers)
    _add_topics_parser(subparsers)

    return parser


def _add_init_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the init subparser."""
    init_parser = subparsers.add_parser(
        "init",
        help="[Step 1] Initialise GeistFabrik in a vault (creates _geistfabrik/ directory)",
    )
    init_parser.add_argument(
        "vault",
        type=str,
        help="Path to Obsidian vault",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Reinitialize even if _geistfabrik directory exists",
    )


def _add_invoke_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the invoke subparser."""
    invoke_parser = subparsers.add_parser(
        "invoke",
        help=(
            "[Step 2] Run geists and generate suggestions "
            "(preview mode by default, use --write to save)"
        ),
    )
    invoke_parser.add_argument(
        "vault",
        type=str,
        nargs="?",
        help="Path to Obsidian vault (optional, auto-detects from current directory)",
    )
    invoke_parser.add_argument(
        "--geist",
        type=str,
        help="Run specific geist by ID (e.g., temporal_drift)",
    )
    invoke_parser.add_argument(
        "--geists",
        type=str,
        help=(
            "Run multiple specific geists by ID, comma-separated "
            "(e.g., what_if,concept_drift,surprisal)"
        ),
    )
    invoke_parser.add_argument(
        "--date",
        type=str,
        help="Session date in YYYY-MM-DD format (defaults to today)",
    )
    invoke_parser.add_argument(
        "--timeout",
        type=bounded_int("timeout", MIN_GEIST_TIMEOUT, MAX_GEIST_TIMEOUT),
        default=None,
        help="Geist execution timeout in seconds (1-3600; default: config, 30)",
    )
    invoke_parser.add_argument(
        "--full",
        action="store_true",
        help="Show all filtered suggestions (no sampling, filtering still applies)",
    )
    invoke_parser.add_argument(
        "--no-filter",
        action="store_true",
        dest="no_filter",
        help="Skip filtering pipeline (raw output from all geists)",
    )
    invoke_parser.add_argument(
        "--count",
        type=bounded_int("count", MIN_SESSION_SUGGESTIONS, MAX_SESSION_SUGGESTIONS),
        default=None,
        help="Suggestions in default mode (1-1000; default: config, 5)",
    )
    invoke_parser.add_argument(
        "--write",
        action="store_true",
        help=(
            "Write suggestions to journal note at <vault>/geist journal/YYYY-MM-DD.md "
            "(default: preview only)"
        ),
    )
    invoke_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing session note (use with --write)",
    )
    invoke_parser.add_argument(
        "--diff",
        action="store_true",
        help="Show what changed since last session",
    )
    invoke_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed execution information",
    )
    invoke_parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable performance profiling and diagnostic output for geist execution",
    )
    invoke_parser.add_argument(
        "--explain",
        action="store_true",
        help="Explain execution, filtering, and selection with count-only diagnostics",
    )
    invoke_parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress non-essential output (only show suggestions)",
    )


def _add_test_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the test subparser."""
    test_parser = subparsers.add_parser(
        "test",
        help="[Debug] Test a single geist in isolation",
    )
    test_parser.add_argument(
        "geist_id",
        type=str,
        help="ID of the geist to test",
    )
    test_parser.add_argument(
        "vault",
        type=str,
        help="Path to Obsidian vault",
    )
    test_parser.add_argument(
        "--date",
        type=str,
        help="Session date in YYYY-MM-DD format (defaults to today)",
    )
    test_parser.add_argument(
        "--timeout",
        type=bounded_int("timeout", MIN_GEIST_TIMEOUT, MAX_GEIST_TIMEOUT),
        default=None,
        help="Geist execution timeout in seconds (1-3600; default: config, 30)",
    )
    test_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed execution information",
    )
    test_parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable performance profiling and diagnostic output",
    )


def _add_test_all_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the test-all subparser."""
    test_all_parser = subparsers.add_parser(
        "test-all",
        help="[Debug] Test all geists and report results",
    )
    test_all_parser.add_argument(
        "vault",
        type=str,
        help="Path to Obsidian vault",
    )
    test_all_parser.add_argument(
        "--date",
        type=str,
        help="Session date in YYYY-MM-DD format (defaults to today)",
    )
    test_all_parser.add_argument(
        "--timeout",
        type=bounded_int("timeout", MIN_GEIST_TIMEOUT, MAX_GEIST_TIMEOUT),
        default=None,
        help="Geist execution timeout in seconds (1-3600; default: config, 30)",
    )
    test_all_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed execution information",
    )
    test_all_parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable performance profiling and diagnostic output",
    )


def _add_stats_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the stats subparser."""
    stats_parser = subparsers.add_parser(
        "stats",
        help="Show vault statistics and health metrics",
    )
    stats_parser.add_argument(
        "vault",
        type=str,
        nargs="?",
        help="Path to Obsidian vault (optional, auto-detects from current directory)",
    )
    stats_parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed statistics and breakdowns",
    )
    stats_parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON for scripting",
    )
    stats_parser.add_argument(
        "--history",
        type=bounded_int("history", 1, 36500),
        default=30,
        help="Days of session history to analyze (1-36500; default: 30)",
    )


def _add_validate_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the validate subparser."""
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate Tracery and import trusted code geists for pre-flight checks",
    )
    validate_parser.add_argument(
        "vault",
        type=str,
        nargs="?",
        help="Path to Obsidian vault (optional, auto-detects from current directory)",
    )
    validate_parser.add_argument(
        "--geist",
        type=str,
        help="Validate specific geist by ID",
    )
    validate_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors",
    )
    validate_parser.add_argument(
        "--format",
        type=str,
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    validate_parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed validation information",
    )


def _add_topics_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Inspect local derived topic tags without loading models or plugins."""
    parser = subparsers.add_parser("topics", help="Inspect automatically extracted topics")
    parser.add_argument("vault", nargs="?", help="Vault path (auto-detect if omitted)")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--note", help="Note path, title or [[link]] to inspect")
    selection.add_argument("--topic", help="Exact topic label whose source notes to inspect")
    parser.add_argument("--limit", type=bounded_int("limit", 1, 1000), default=50)
    parser.add_argument("--json", action="store_true", help="Print a structured JSON report")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild all eligible topics")
    parser.add_argument(
        "--explain", action="store_true", help="Explain candidate decisions for --note"
    )
    parser.add_argument("--verbose", "-v", action="store_true")


# Resolve implementations after parsing: help and invalid arguments need no runtime stack.
COMMANDS: dict[str, str] = {
    "init": "InitCommand",
    "invoke": "InvokeCommand",
    "test": "TestCommand",
    "test-all": "TestAllCommand",
    "stats": "StatsCommand",
    "validate": "ValidateCommand",
    "topics": "TopicsCommand",
}


def _configure_logging(args: argparse.Namespace) -> None:
    """Map CLI verbosity flags to the root logging level.

    The library itself never configures logging (it only ever gets a logger
    and emits). Without this, Python's last-resort handler swallows everything
    below WARNING - so the --debug per-geist timing diagnostics and --verbose
    progress (all emitted via logger.info/debug) would be invisible, which is
    exactly the bug this fixes.
    """
    if getattr(args, "debug", False):
        level = logging.DEBUG
    elif getattr(args, "verbose", False):
        level = logging.INFO
    elif getattr(args, "quiet", False):
        level = logging.ERROR
    else:
        level = logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


def main() -> int:
    """Main CLI entry point.

    Returns:
        Exit code (0 for success, non-zero for error)
    """
    parser = create_parser()
    args = parser.parse_args()

    # Show help if no command specified
    if not args.command:
        parser.print_help()
        return 1

    # Route logger output to the console at the requested verbosity.
    _configure_logging(args)

    # Get command class from registry
    command_name = COMMANDS.get(args.command)
    if command_name is None:
        print(f"Unknown command: {args.command}", file=sys.stderr)
        return 1

    # Create and run the command
    command_class: type[BaseCommand] = getattr(
        import_module(".commands", __package__), command_name
    )
    command = command_class(args)
    return command.run()


if __name__ == "__main__":
    sys.exit(main())
