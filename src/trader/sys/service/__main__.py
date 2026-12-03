"""Guarded Linux entry for the public Core service (Linux plan L8)."""

import sys
from collections.abc import Sequence

from trader.sys.service.process_guard import guard_process


def main(arguments: Sequence[str] | None = None) -> int:
    """Harden before importing the production composition; Core accepts no key descriptor."""
    try:
        guard_process()
    except Exception:  # noqa: BLE001 -- Never print a foreign setup exception.
        sys.stdout.write('{"event":"service","state":"PROTECTION_REFUSED"}\n')
        return 75
    from trader.sys.service.app import main as run  # noqa: PLC0415 -- Guard must run first.

    return run(tuple(sys.argv[1:]) if arguments is None else arguments)


if __name__ == "__main__":
    raise SystemExit(main())
