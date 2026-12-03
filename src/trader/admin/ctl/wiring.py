"""What the ``exchange`` commands need from the outside, as one small interface.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (composition roots build the adapter and hand
    it in), SECURITY.md section 12 (redaction).
Filled in: Phase 2 (AR-P-02). Phase 6 (P6R-08, SI9 single key custody) removed the key reads: Core
    holds no key, vault or signing path, so the wiring builds keyless adapters only.

``ExchangeWiring`` is the seam between the commands and the world. The commands are written
against it and against the ``ExchangeAdapter`` Protocol; tests hand them a fake wiring, and the
real one (``real_wiring.BinanceWiring``) builds the transport and the keyless Binance adapter.
Nothing in this module touches the network or a clock.

``ReadKeyInfo`` is what a status report may know about a read key: its label, algorithm and the
fingerprint of its PUBLIC key (``render.status_report_lines``). ``api_key_id`` is carried only so
that the caller can register it with an output masker; it is excluded from ``repr`` and never
printed.
"""

from dataclasses import dataclass, field
from typing import Final, Protocol

from trader.adapters.base.interface import ExchangeAdapter

FINGERPRINT_SHORT_CHARS: Final = 16
"""Characters of the public-key fingerprint shown in reports. Display bound, no document id."""


@dataclass(frozen=True, slots=True)
class ReadKeyInfo:
    """Public facts about a read key. The API key id is for masking only."""

    label: str
    algorithm: str
    fingerprint_sha256: str
    api_key_id: str = field(repr=False)

    @property
    def short_fingerprint(self) -> str:
        """The first 16 hex characters of the public-key fingerprint (enough to recognise it)."""
        return self.fingerprint_sha256[:FINGERPRINT_SHORT_CHARS]


class ExchangeWiring(Protocol):
    """The world as the ``exchange`` commands see it: keyless public reads only."""

    def public_adapter(self, *, clock_samples: int | None = None) -> ExchangeAdapter:
        """An adapter that reads public endpoints only and holds no key. Not yet connected.

        ``clock_samples`` lowers the number of time probes of one clock round (None keeps the
        default of the clock policy); a ping costs one request per probe plus three (the first
        reading of the server time, the warm-up of the clock round and the listing).

        Called from inside the running event loop that will use it.
        """
