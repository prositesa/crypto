"""Neutral masked output of public command routes.

Owner document: SECURITY.md section 12 (private PEM headers are redacted), Phase 3 public
market diagnostics and Phase 4 R12 (no Vault dependency). Filled in: Phase 4 (AR-P-04).
Public routes register no secrets; this preserves the behavior of their formerly empty masker.
"""

import re
from dataclasses import dataclass
from typing import Final, Protocol, TextIO

from trader.config.secret_scan import REDACTED

_PRIVATE_PEM: Final = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


class LineSink(Protocol):
    """A destination for one line (including existing secret-aware emitters)."""

    def line(self, text: str = "") -> None:
        """Write one line."""
        ...


@dataclass(frozen=True, slots=True)
class StreamSink:
    """A public output stream: redact any line containing a private PEM header."""

    stream: TextIO

    def line(self, text: str = "") -> None:
        """Write the masked line and flush it."""
        self.stream.write((REDACTED if _PRIVATE_PEM.search(text) else text) + "\n")
        self.stream.flush()
