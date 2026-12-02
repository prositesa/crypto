"""What the ``exchange`` commands need from the outside, as one small interface.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (composition roots build the adapter and hand
    it in), SECURITY.md SC-D03 (secrets only through the Vault) and section 12 (redaction),
    DEPLOYMENT_DESKTOP.md DP-W2 (read key created by the user).
Filled in: Phase 2 (AR-P-02); ``key_model`` was added in the Phase 2 follow-up of 2026-10-10.

``ExchangeWiring`` is the seam between the commands and the world. The commands are written
against it and against the ``ExchangeAdapter`` Protocol; tests hand them a fake wiring, and the
real one (``binance_wiring``) builds the Vault, the transport and the Binance adapter. Nothing in
this module touches the network, the Vault or a clock.

``ReadKeyInfo`` is what a command may know about the read key: its label, algorithm and the
fingerprint of its PUBLIC key. ``api_key_id`` is carried only so that the caller can register it
with the output masker; it is excluded from ``repr`` and never printed.
"""

from dataclasses import dataclass, field
from typing import Final, Protocol

from trader.adapters.base.interface import ExchangeAdapter
from trader.store.grade import SqliteGradeRecord
from trader_domain.key_model import ExchangeKeyModel

FINGERPRINT_SHORT_CHARS: Final = 16
"""Characters of the public-key fingerprint shown in reports. Display bound, no document id."""


class KeyNotReadyError(Exception):
    """The read key cannot be used yet. The message names the fix; it never names a value."""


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
    """The world as the ``exchange`` commands see it."""

    def key_model(self) -> ExchangeKeyModel:
        """The key model in force (configuration key ``sec.exchange_key.model``, SECURITY SC-D03).

        It decides how the permission flags of the key are judged. It has no default here: the
        one default lives in the configuration registry.
        """

    def read_key(self, label: str) -> ReadKeyInfo:
        """Check that the key ``label`` is complete and return its public facts.

        Raises:
            KeyNotReadyError: no such key, a damaged pair, or no API key id stored yet.
        """

    def public_adapter(self, *, clock_samples: int | None = None) -> ExchangeAdapter:
        """An adapter that reads public endpoints only and holds no key. Not yet connected.

        ``clock_samples`` lowers the number of time probes of one clock round (None keeps the
        default of the clock policy); a ping costs one request per probe plus three (the first
        reading of the server time, the warm-up of the clock round and the listing).

        Called from inside the running event loop that will use it.
        """

    def read_adapter(self, label: str) -> ExchangeAdapter:
        """An adapter that signs reads with the key ``label``. Not yet connected.

        Called from inside the running event loop that will use it.

        Raises:
            KeyNotReadyError: the key cannot be loaded.
        """

    def sqlite_grade(self) -> SqliteGradeRecord:
        """The SQLite release grade of the Store (DP-HC01). Opens no database file."""
