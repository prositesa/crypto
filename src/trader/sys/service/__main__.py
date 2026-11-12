"""Guarded Linux entry for the public Core service (Linux plan L8)."""

import sys
from collections.abc import Sequence

from trader.admin.vault.process_guard import guard_process


def main(arguments: Sequence[str] | None = None) -> int:
    """Harden before importing production composition or accepting a key descriptor."""
    try:
        guard_process()
        # FN15: every later diagnostic line of this process (logging without a handler,
        # uncaught, thread and unraisable exceptions) is redacted on stderr; stdout stays JsonLog.
        from trader.obs.log_sink import install_core_log_sinks  # noqa: PLC0415 -- Guard first.

        install_core_log_sinks(sys.stderr)
    except Exception:  # noqa: BLE001 -- Never print a foreign setup exception.
        sys.stdout.write('{"event":"service","state":"PROTECTION_REFUSED"}\n')
        return 75
    from trader.sys.service.app import main as run  # noqa: PLC0415 -- Guard must run first.

    return run(tuple(sys.argv[1:]) if arguments is None else arguments)


if __name__ == "__main__":
    raise SystemExit(main())
