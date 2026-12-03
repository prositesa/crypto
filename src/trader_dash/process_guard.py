"""Native post-exec protection for the final portal process before private TLS intake.

The fixed zero-argument algorithm is reused from the accepted SafeBox bridge.
This independent stdlib leaf keeps the dashboard process boundary unchanged.
Original identity, capabilities, groups and descriptor ownership remain with callers.
"""

import os
import resource
import sys
from typing import Final

_PRIVATE_UMASK: Final = 0o077
_PR_GET_DUMPABLE: Final = 3
_PR_SET_DUMPABLE: Final = 4
_PR_SET_NO_NEW_PRIVS: Final = 38
_PR_GET_NO_NEW_PRIVS: Final = 39
_REFUSAL: Final = "DASH_PROCESS_GUARD_REFUSED"


class ProcessGuardError(ValueError):
    """This target's native protections were not established; accept no custody."""


def guard_process() -> None:
    """Set and verify this process's umask077/core0/NNP1/dumpable0 after exec.

    Never change identity, groups, capabilities or descriptors, restore weaker
    settings, or substitute a parent-process observation for this target.
    """
    if sys.platform != "linux":
        raise ProcessGuardError(_REFUSAL)
    ready = False
    library = call = None
    try:
        os.umask(_PRIVATE_UMASK)
        if os.umask(_PRIVATE_UMASK) == _PRIVATE_UMASK:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            if resource.getrlimit(resource.RLIMIT_CORE) == (0, 0):
                import ctypes  # noqa: PLC0415 -- Fixed native binding stays local to this operation.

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
                    call(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) == 0
                    and call(_PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0) == 1
                    and call(_PR_SET_DUMPABLE, 0, 0, 0, 0) == 0
                    and call(_PR_GET_DUMPABLE, 0, 0, 0, 0) == 0
                )
    except Exception:  # noqa: BLE001 -- Foreign setup failures become one visible fixed refusal.
        ready = False
    finally:
        del library, call
    if not ready:
        raise ProcessGuardError(_REFUSAL) from None
