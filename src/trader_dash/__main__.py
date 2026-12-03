"""Original local HTTPS portal entry; no provider, key or trading argument."""

import sys
from collections.abc import Sequence

from trader_dash.process_guard import ProcessGuardError, guard_process


def main(arguments: Sequence[str]) -> int:
    """Protect this final image before importing the private TLS consumer."""
    try:
        guard_process()
    except ProcessGuardError:
        return 78
    from trader_dash.server import main as server_main  # noqa: PLC0415 -- Only after post-exec protection.

    return server_main(arguments)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
