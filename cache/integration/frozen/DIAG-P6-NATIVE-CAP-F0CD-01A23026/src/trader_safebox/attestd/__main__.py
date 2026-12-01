"""IMAGE's isolated `python -I -B -m trader_safebox.attestd` entry point."""

from trader_safebox.attestd.runtime import main

if __name__ == "__main__":
    raise SystemExit(main())
