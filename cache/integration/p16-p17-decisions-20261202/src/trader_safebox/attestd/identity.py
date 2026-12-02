"""Measured clock identity DATA and its actual native-owner port (private v2).

Constructing this record proves no peer, namespace or approval. The concrete
Root-authenticated helper adapter owns the ephemeral kernel proof. No native
FFI, product import or subprocess escape belongs to the SAFE_BOX package.
"""

import re
from dataclasses import dataclass
from typing import Protocol

_BOOT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_MAX_NS = 2**63 - 1


class IdentityError(ValueError):
    """Fixed DATA refusal; never an indication of native authority."""


@dataclass(frozen=True, slots=True)
class ContextIdentity:
    boot_id: str
    time_namespace: str
    measured_mono_ns: int

    def __post_init__(self) -> None:
        if (
            type(self.boot_id) is not str
            or _BOOT.fullmatch(self.boot_id) is None
            or type(self.time_namespace) is not str
            or _DOMAIN.fullmatch(self.time_namespace) is None
            or type(self.measured_mono_ns) is not int
            or not 0 <= self.measured_mono_ns <= _MAX_NS
        ):
            raise IdentityError("native clock identity DATA refused")


class IdentityPort(Protocol):
    async def measure(self) -> ContextIdentity:
        """Refresh through the real Root-authenticated native metadata owner."""
        ...

    async def measure_cached(self) -> ContextIdentity:
        """Recheck still-fresh actual local anchors; NEVER perform a wire request."""
        ...
