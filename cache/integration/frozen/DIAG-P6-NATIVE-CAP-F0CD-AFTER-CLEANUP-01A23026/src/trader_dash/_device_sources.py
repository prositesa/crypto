"""Production source selection for native time and operating-system entropy.

Owned mechanics may inject sources; production requires SystemClock and
os.urandom before file or endpoint creation.
"""

from __future__ import annotations

import os

from trader_domain.clock import SystemClock


class _SourceChangedError(ValueError):
    """Production was given a non-native clock or entropy source."""


def _native_sources(clock: object, random_bytes: object) -> None:
    """Validate production inputs without reading time or creating a file."""
    if type(clock) is not SystemClock or random_bytes is not os.urandom:
        raise _SourceChangedError("CUSTODY_NATIVE_SOURCES_REQUIRED")
