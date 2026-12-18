"""Offline operations. No HTTP upload, remote lookup or network fallback."""
import argparse
import json
import os
from pathlib import Path

from .inventory import inventory


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["discover"])
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--limit", type=int, default=100)
    args = p.parse_args()
    if args.limit < 1:
        p.error("Positive sample size required")
    print(json.dumps(inventory(args.source.resolve(), limit=args.limit), ensure_ascii=False))


if __name__ == "__main__":
    main()
