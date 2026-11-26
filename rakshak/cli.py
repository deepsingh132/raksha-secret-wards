"""Command-line entry point."""
from __future__ import annotations

import argparse

from .pipeline import run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RAKSHA Secret Wards privacy firewall")
    parser.add_argument("--input", required=True, help="read-only input folder")
    parser.add_argument("--output", required=True, help="empty output folder")
    args = parser.parse_args(argv)
    return run(args.input, args.output)
