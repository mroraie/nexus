"""Nexus CLI - Phase 1: extract characters from a text using the OpenAI API."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from backend.errors import NexusError
from backend.pipeline import RunPaths, run

PROJECT_ROOT = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="nexus",
        description="Extract main and secondary characters from a UTF-8 text file.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=PROJECT_ROOT / "input.txt",
        help="UTF-8 input text file (default: input.txt).",
    )
    parser.add_argument(
        "--prompt",
        type=Path,
        default=PROJECT_ROOT / "prompt.txt",
        help="Prompt template file (default: prompt.txt).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "output.json",
        help="JSON output file (default: output.json).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose (debug) logging.",
    )
    return parser.parse_args()


def main() -> int:
    """Run the CLI and return a process exit code."""
    args = parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    try:
        characters = run(
            RunPaths(input=args.input, prompt=args.prompt, output=args.output)
        )
    except NexusError as exc:
        logging.error("%s", exc)
        return 1
    except KeyboardInterrupt:
        logging.warning("Interrupted by user.")
        return 130

    main_count = sum(1 for character in characters if character["role"] == "main")
    secondary_count = len(characters) - main_count
    logging.info(
        "Done: %d character(s) (%d main, %d secondary).",
        len(characters),
        main_count,
        secondary_count,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
