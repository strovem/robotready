"""Allow `python3 -m robotready` to run the offline CLI demo."""

from robotready.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
