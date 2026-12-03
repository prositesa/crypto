"""Linux L8 metadata selfcheck: process guard, registry, bootstrap and its Unix IPC path only.

Core holds no exchange key, vault or signing path (P6R-08, SI9 single key custody: the keys live
only in the SafeBox), so nothing here looks for a vault. No delivered descriptor is accepted and no
key is requested. Success does not prove account readiness.
"""

import sys
from collections.abc import Sequence

from trader.config.settings import Settings
from trader.sys.service.process_guard import guard_process


def check(settings: Settings) -> bool:
    """Observe the bootstrap's Unix IPC path without touching a key."""
    try:
        return settings.bootstrap.ipc_socket_path() is not None
    except (OSError, ValueError):
        return False


def _configuration(words: tuple[str, ...]) -> Settings:
    from trader.config.settings import load_settings  # noqa: PLC0415 -- Guarded caller.
    from trader.sys.service.app import parse_arguments  # noqa: PLC0415

    if "--vault-key-fd" in words:
        raise ValueError("selfcheck accepts no key descriptor")
    return load_settings(parse_arguments(words).bootstrap, ())


def main(arguments: Sequence[str] | None = None) -> int:
    try:
        guard_process()
        from trader.sys.service.app import JsonLog  # noqa: PLC0415

        words = tuple(sys.argv[1:]) if arguments is None else tuple(arguments)
        good = check(_configuration(words))
    except Exception:  # noqa: BLE001 -- Selfcheck emits no foreign exception or argument text.
        sys.stdout.write('{"event":"selfcheck","state":"REFUSED"}\n')
        return 1
    else:
        JsonLog(sys.stdout).emit("selfcheck", state="PASS" if good else "REFUSED")
        return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
