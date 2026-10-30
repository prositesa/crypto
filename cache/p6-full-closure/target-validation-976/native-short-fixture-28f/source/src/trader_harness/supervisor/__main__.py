"""B6 Linux runner entry point; startup establishes actual kernel custody first."""

from trader_harness.supervisor.startup import main

if __name__ == "__main__":
    raise SystemExit(main())
