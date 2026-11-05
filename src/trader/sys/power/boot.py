"""Linux boot-identity reads and equality, without inferring the restart cause."""

import re
from pathlib import Path
from typing import Final

BOOT_ID_PATH: Final = Path("/proc/sys/kernel/random/boot_id")
MAX_BOOT_ID_BYTES: Final = 128
_BOOT_ID: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def valid_boot_id(value: object) -> str:
    if type(value) is not str or _BOOT_ID.fullmatch(value) is None:
        raise ValueError("boot id must be a canonical lowercase Linux boot UUID")
    return value


def read_boot_id(path: Path = BOOT_ID_PATH) -> str:
    with path.open("rb") as stream:
        payload = stream.read(MAX_BOOT_ID_BYTES + 1)
    if len(payload) > MAX_BOOT_ID_BYTES:
        raise ValueError("boot id exceeds the size bound")
    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("boot id must be ASCII") from error
    return valid_boot_id(text.removesuffix("\n"))


def same_boot(previous_boot_id: str, current_boot_id: str) -> bool:
    """Return only UUID equality; HOST_REBOOT does not prove a power cut."""
    previous = valid_boot_id(previous_boot_id)
    current = valid_boot_id(current_boot_id)
    return previous == current
