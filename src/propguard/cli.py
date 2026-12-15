"""Command line entry point: ``propguard mcp`` starts the MCP server over stdio."""

from __future__ import annotations

import argparse
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="propguard", description="Deterministic pre-trade risk guardrails.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("mcp", help="run the MCP server over stdio")
    args = parser.parse_args(argv)
    if args.command == "mcp":
        from propguard import mcp_server

        mcp_server.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
