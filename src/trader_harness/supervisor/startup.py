"""Linux B6/R12 startup custody (brain AMENDMENT6 and SI4.7).

The runner never reads an account home, imports a vault/IMAGE/SAFE_BOX module or
spawns a CLI. Its process guard is the local B6 copy permitted by the brain plan;
the existing vault implementation is outside the harness import boundary.
"""

import ctypes
import os
import resource
import secrets
import sys
from enum import StrEnum
from typing import Final

from trader_domain.brain_catalog import UID_OF, ProviderId

_PRIVATE_UMASK: Final = 0o077
_PR_GET_DUMPABLE: Final = 3
_PR_SET_DUMPABLE: Final = 4
_NONCE_BYTES: Final = 16


class StartupCode(StrEnum):
    PLATFORM_UNAVAILABLE = "PLATFORM_UNAVAILABLE"
    PROCESS_GUARD_REFUSED = "PROCESS_GUARD_REFUSED"
    RUNNER_UID_REFUSED = "RUNNER_UID_REFUSED"
    CONFIGURATION_UNAVAILABLE = "CONFIGURATION_UNAVAILABLE"
    CLI_INSTALL_PIN_UNAVAILABLE = "CLI_INSTALL_PIN_UNAVAILABLE"
    CLI_OBSERVATION_UNAVAILABLE = "CLI_OBSERVATION_UNAVAILABLE"
    ACTIVE_ACCOUNT_UNAVAILABLE = "ACTIVE_ACCOUNT_UNAVAILABLE"


class StartupHeldError(RuntimeError):
    """One fixed machine code, without a path, metadata, output or foreign detail."""

    def __init__(self, code: StartupCode) -> None:
        super().__init__(code.value)
        self.code = code


def guard_process() -> None:
    """Establish and verify the actual Linux protections before any startup input.

    Failure never restores a weaker state. No caller-supplied success flag or
    foreign error text can substitute for the kernel and resource observations.
    """
    if sys.platform != "linux":
        raise StartupHeldError(StartupCode.PLATFORM_UNAVAILABLE)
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
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError, OverflowError):
        ready = False
    finally:
        del library, call
    if not ready:
        raise StartupHeldError(StartupCode.PROCESS_GUARD_REFUSED) from None


def require_runner_uid(provider: ProviderId) -> int:
    """Bind the provider selection to the real/effective kernel uid, never a flag."""
    if type(provider) is not ProviderId:
        raise StartupHeldError(StartupCode.RUNNER_UID_REFUSED)
    uid = UID_OF[provider] + 30
    if os.getuid() != uid or os.geteuid() != uid:
        raise StartupHeldError(StartupCode.RUNNER_UID_REFUSED)
    return uid


def start_nonce() -> str:
    """Fresh 128-bit native randomness for this one connection's HELLO."""
    return secrets.token_hex(_NONCE_BYTES)
