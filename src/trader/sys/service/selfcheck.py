"""Linux L8 metadata selfcheck: registry, bootstrap, public schema and vault modes only.

No vault content is opened, no delivered descriptor is accepted and no key is
requested. Presence/mode success does not prove decryption or account readiness.
"""

import os
import stat
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from trader.config.settings import Settings
from trader_domain.health_wire import READ_ONLY_VERBS, CoreHealth

_DIRECTORY_MODE: Final = 0o700
_FILE_MODE: Final = 0o600


def _vault_metadata(directory: Path) -> bool:
    if directory.resolve(strict=True) != directory:
        return False
    uid = os.geteuid()
    for parent in (*reversed(directory.parents), directory):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, uid) or info.st_mode & 0o022:
            return False
    info = directory.lstat()
    if info.st_uid != uid or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE:
        return False
    primary = (directory / "vault.tv1").lstat()
    return (
        stat.S_ISREG(primary.st_mode)
        and primary.st_uid == uid
        and stat.S_IMODE(primary.st_mode) == _FILE_MODE
        and primary.st_nlink == 1
    )


def check(settings: Settings, *, vault_directory: Path) -> bool:
    """Observe metadata without touching a key or claiming native decryption success."""
    try:
        if settings.bootstrap.ipc_socket_path() is None:
            return False
        if READ_ONLY_VERBS != ("health", "market.snapshot", "market.subscribe"):
            return False
        if set(CoreHealth.model_fields) != {
            "ts_utc_ns",
            "ts_mono_ns",
            "service_state",
            "store_state",
            "vault_state",
            "preflight_state",
            "non_flat",
            "last_protect_verified_ns",
        }:
            return False
        return _vault_metadata(vault_directory)
    except (OSError, ValueError):
        return False


def _configuration(words: tuple[str, ...]) -> Settings:
    from trader.config.settings import load_settings  # noqa: PLC0415 -- Guarded caller.
    from trader.sys.service.app import parse_arguments  # noqa: PLC0415

    if "--vault-key-fd" in words:
        raise ValueError("selfcheck accepts no key descriptor")
    return load_settings(parse_arguments(words).bootstrap, ())


def main(arguments: Sequence[str] | None = None) -> int:
    from trader.admin.vault.process_guard import guard_process  # noqa: PLC0415 -- Before custody imports.

    try:
        guard_process()
        from trader.admin.vault.production import VAULT_DIRECTORY  # noqa: PLC0415
        from trader.sys.service.app import JsonLog  # noqa: PLC0415

        words = tuple(sys.argv[1:]) if arguments is None else tuple(arguments)
        good = check(_configuration(words), vault_directory=Path(VAULT_DIRECTORY))
    except Exception:  # noqa: BLE001 -- Selfcheck emits no foreign exception or argument text.
        sys.stdout.write('{"event":"selfcheck","state":"REFUSED"}\n')
        return 1
    else:
        JsonLog(sys.stdout).emit("selfcheck", state="PASS" if good else "REFUSED")
        return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
