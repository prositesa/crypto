"""The real world of the ``exchange`` commands: Vault keys, the HTTP transport, ``BinanceAdapter``.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (the composition root builds the adapter and
    hands it in), SECURITY.md SC-D03 and section 12 (the signing key stays in the Vault, outbound
    text is scrubbed), research/binance.md BX-ENV-01 and BX-SEC-05 (the hosts), BX-CFG-01 (hosts are
    configuration), DEPLOYMENT_DESKTOP.md DP-W2 (the read key is made by the user), DP-HC01.
Filled in: Phase 2 (AR-P-02).

``BinanceWiring`` implements ``ExchangeWiring``. It is the only place where the pieces meet:

* ``read_key`` checks, without reading the private key, that the key pair exists, is complete and
  has its API key id (the id is carried for masking only);
* ``read_adapter`` loads the signer from the Vault (``KeyManager.signer`` checks that the private
  key belongs to the stored public key), wraps it for Binance (base64 of the raw signature) and
  builds ``BinanceAdapter`` over a transport that allows only the configured origins;
* ``public_adapter`` builds the same adapter WITHOUT credentials and without the spot origin, so a
  ping cannot sign anything and cannot even name the host of ``apiRestrictions``;
* ``sqlite_grade`` grades the SQLite release with an empty ``Store``: no database file is opened.

The origins are the production hosts of research/binance.md (BX-ENV-01 and BX-SEC-05). The
configuration keys that should hold them (``exchange.rest_base``) are not registered yet, and the
command line deliberately has no option for an origin: the key id travels to the host, so the host
is not something a typed argument or a pasted line may choose. Tests build ``BinanceWiring`` with
settings that point at a loopback server.

The transport is created inside the event loop that uses it (``create_transport`` requires that),
so ``public_adapter`` and ``read_adapter`` are called from inside the running loop.
"""

from typing import Final

from trader.adapters.base.interface import ExchangeAdapter
from trader.adapters.base.transport import (
    Base64SigningKey,
    HttpTransport,
    PatternScrubber,
    Secret,
    TransportKind,
    create_transport,
)
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings, ReadCredentials
from trader.admin.ctl.wiring import KeyNotReadyError, ReadKeyInfo
from trader.admin.vault.errors import KeyNotFoundError, KeyRecordCorruptError
from trader.admin.vault.keypairs import KeyManager, private_entry
from trader.admin.vault.scrub import Masker
from trader.admin.vault.vault import Vault
from trader.store import Store
from trader.store.grade import SqliteGradeRecord
from trader_domain.clock import Clock

PRODUCTION_FUTURES_ORIGIN: Final = "https://fapi.binance.com"
"""BX-ENV-01: the production REST base of USD-M Futures."""
PRODUCTION_SPOT_ORIGIN: Final = "https://api.binance.com"
"""BX-SEC-05: the host of ``GET /sapi/v1/account/apiRestrictions`` (not the futures host)."""


def production_settings() -> BinanceReadSettings:
    """The settings of the real exchange.

    ``sync_clock_on_connect`` is off because the preflight measures the clock offset itself, once:
    leaving it on would make every command measure it twice.
    """
    return BinanceReadSettings(
        futures_origin=PRODUCTION_FUTURES_ORIGIN,
        spot_origin=PRODUCTION_SPOT_ORIGIN,
        sync_clock_on_connect=False,
    )


class BinanceWiring:
    """The ``ExchangeWiring`` of the real program. See the module docstring."""

    def __init__(
        self,
        *,
        keys: KeyManager,
        vault: Vault,
        clock: Clock,
        masker: Masker,
        settings: BinanceReadSettings,
        transport_kind: TransportKind = TransportKind.HTTPX2,
        allow_plaintext_loopback: bool = False,
    ) -> None:
        """Keep the parts. Nothing is read, opened or sent here.

        ``allow_plaintext_loopback`` lets the transport talk plain HTTP to a loopback address; it
        exists for the tests that run a fake server and is never set by ``entry``.
        """
        self._keys = keys
        self._vault = vault
        self._clock = clock
        self._masker = masker
        self._settings = settings
        self._transport_kind = transport_kind
        self._allow_plaintext_loopback = allow_plaintext_loopback

    # -- the key -----------------------------------------------------------------------------

    def read_key(self, label: str) -> ReadKeyInfo:
        """Check that the key pair ``label`` is complete and return its public facts.

        Raises:
            KeyNotReadyError: no such key, a damaged record, a missing private key, or no API key
                id. The message names the command that fixes it.
            VaultError: the Vault itself refused (for example the Credential Manager).
        """
        try:
            record = self._keys.record(label)
        except KeyNotFoundError:
            raise KeyNotReadyError(
                f"no key pair labelled {label}. Make one with: key generate {label}"
            ) from None
        except KeyRecordCorruptError:
            raise KeyNotReadyError(
                f"the stored record of the key pair {label} is damaged; do not use it. "
                f"Delete it with: key delete {label}, then make a new pair"
            ) from None
        if not self._vault.exists(private_entry(label)):
            raise KeyNotReadyError(
                f"the key pair {label} has no private key in the Vault. "
                f"Delete it with: key delete {label}, then make a new pair"
            )
        if record.api_key_id is None:
            raise KeyNotReadyError(
                f"the key pair {label} has no API key id yet. After creating the API key at the "
                f"exchange with the public key, run: key set-id {label}"
            )
        return ReadKeyInfo(
            label=label,
            algorithm=record.algorithm.value,
            fingerprint_sha256=record.fingerprint_sha256,
            api_key_id=record.api_key_id,
        )

    # -- the adapters --------------------------------------------------------------------------

    def _scrubber(self, *registered: str) -> PatternScrubber:
        """A scrubber that knows every secret of the run (the masker's) and the given texts."""
        return PatternScrubber(secrets=registered, extra=(self._masker.mask,))

    def _transport(self, settings: BinanceReadSettings, scrubber: PatternScrubber) -> HttpTransport:
        return create_transport(
            self._transport_kind,
            settings.transport_settings(allow_plaintext_loopback=self._allow_plaintext_loopback),
            self._clock,
            scrubber,
        )

    def public_adapter(self, *, clock_samples: int | None = None) -> ExchangeAdapter:
        """A keyless adapter on the futures origin only. Not yet connected."""
        policy = self._settings.clock_policy
        if clock_samples is not None:
            policy = policy.model_copy(update={"sample_count": clock_samples})
        settings = self._settings.model_copy(update={"spot_origin": None, "clock_policy": policy})
        return BinanceAdapter(settings, self._transport(settings, self._scrubber()), self._clock)

    def read_adapter(self, label: str) -> ExchangeAdapter:
        """An adapter that signs reads with the read key ``label``. Not yet connected.

        Raises:
            KeyNotReadyError: the key pair is incomplete (see ``read_key``).
            VaultError: the signer could not be loaded (missing private key, mismatch, Vault).
        """
        info = self.read_key(label)
        signer = self._keys.signer(label)
        credentials = ReadCredentials(
            signing_key=Base64SigningKey(signer), api_key=Secret(info.api_key_id)
        )
        transport = self._transport(self._settings, self._scrubber(info.api_key_id))
        return BinanceAdapter(self._settings, transport, self._clock, credentials=credentials)

    # -- the Store -----------------------------------------------------------------------------

    def sqlite_grade(self) -> SqliteGradeRecord:
        """The release grade of the SQLite behind ``import sqlite3`` (DP-HC01).

        An empty ``Store`` has no handle, so it opens no file and the single-writer invariants are
        true of zero handles; the report lists that limit as NV-STORE-HANDLES.
        """
        return Store(self._clock).grade()
