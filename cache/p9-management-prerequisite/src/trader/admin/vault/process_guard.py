"""Protect a secret-capable Linux process before it takes custody of any key.

Owner: Linux port L6, SECURITY and Q-SI3-1/A3. Public market/risk routes remain
outside the vault package. Both protected composition roots call this guard
before importing their credential backend or reading a delivered key.
"""

import ctypes
import os
import resource

_PRIVATE_UMASK = 0o077
_PR_GET_DUMPABLE = 3
_PR_SET_DUMPABLE = 4
_REFUSAL = "Linux process secret protections could not be established"


class ProcessGuardError(RuntimeError):
    """The native process protections were not established; take no secret."""


def guard_process() -> None:
    """Establish and verify umask077, no core dumps and non-dumpable memory.

    These settings belong to this process. Failure refuses secret composition;
    it never restores a weaker setting or exposes a foreign exception detail.
    """
    ready = False
    library = call = None
    try:
        os.umask(_PRIVATE_UMASK)
        if os.umask(_PRIVATE_UMASK) == _PRIVATE_UMASK:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            if resource.getrlimit(resource.RLIMIT_CORE) == (0, 0):
                library = ctypes.CDLL(None, use_errno=True)
                call = library.prctl
                call.argtypes = [
                    ctypes.c_int,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                ]
                call.restype = ctypes.c_int
                ready = (
                    call(_PR_SET_DUMPABLE, 0, 0, 0, 0) == 0
                    and call(_PR_GET_DUMPABLE, 0, 0, 0, 0) == 0
                )
    except Exception:  # noqa: BLE001 - foreign setup failures become one fixed refusal
        ready = False
    finally:
        del library, call
    if not ready:
        raise ProcessGuardError(_REFUSAL) from None
