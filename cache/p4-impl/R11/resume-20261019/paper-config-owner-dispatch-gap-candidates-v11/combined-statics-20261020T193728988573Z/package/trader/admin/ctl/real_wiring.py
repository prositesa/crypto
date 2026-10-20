"""The real world of the ``exchange`` commands: Vault keys, the HTTP transport, ``BinanceAdapter``.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (the composition root builds the adapter and
    hands it in), SECURITY.md SC-D03 and section 12 (the signing key stays in the Vault, outbound
    text is scrubbed), research/binance.md BX-ENV-01 and BX-SEC-05 (the hosts), BX-CFG-01 (hosts are
    configuration), DEPLOYMENT_DESKTOP.md DP-W2 (the read key is made by the user), DP-HC01.
Filled in: Phase 2 (AR-P-02); the key model was added in the Phase 2 follow-up of 2026-10-10.

``BinanceWiring`` implements ``ExchangeWiring``. It is the only place where the pieces meet:

* ``read_key`` checks that the public record of the key pair exists, is intact and has its API key
  id (the id is carried for masking only). It does not touch the private entry, not even to test
  that it exists: on the Windows Vault an existence test reads the whole credential, so it would
  load the private key as text that cannot be wiped (``WindowsVault.exists``);
* ``read_adapter`` loads the signer from the Vault (``KeyManager.signer`` checks that the private
  key belongs to the stored public key; it is the only place on this path that reads the private
  entry, and it refuses a pair that has no private half), wraps it for Binance (base64 of the raw
  signature) and builds ``BinanceAdapter`` over a transport that allows only the configured
  origins;
* ``public_adapter`` builds the same adapter WITHOUT credentials and without the spot and COIN-M
  origins, so a ping cannot sign anything and cannot even name the hosts of ``apiRestrictions`` or
  of the COIN-M reads (it has no line about COIN-M: only a signed read can say anything there);
* ``sqlite_grade`` grades the SQLite release with an empty ``Store``: no database file is opened.

The origins are the production hosts of research/binance.md (BX-ENV-01 and BX-SEC-05) and the COIN-M
host of the flatness read (``dapi``, set exactly like the futures one). The
configuration keys that should hold them (``exchange.rest_base``) are not registered yet, and the
command line deliberately has no option for an origin: the key id travels to the host, so the host
is not something a typed argument or a pasted line may choose. Tests build ``BinanceWiring`` with
settings that point at a loopback server.

Everything else the read adapter needs from the configuration is read from it here (review finding
F9, GL 4.1): ``exec.recv_window_ms``, ``rate.ip_weight_fraction`` and the ``time.*`` thresholds of
the clock estimator. ``read_settings`` takes any source of configuration values (``Settings`` of
the loader fits); until ``core.db`` rows exist (Phase 5) ``production_settings`` reads the registry
defaults through ``RegistryDefaults``, so the same code path serves both and a stored value will
reach the signed request without another change here.

The transport is created inside the event loop that uses it (``create_transport`` requires that),
so ``public_adapter`` and ``read_adapter`` are called from inside the running loop.
"""

from typing import Final, Protocol, cast

from trader.adapters.base.interface import ExchangeAdapter
from trader.adapters.base.transport import (
    Base64SigningKey,
    HttpTransport,
    PatternScrubber,
    Secret,
    TransportKind,
    create_transport,
)
from trader.adapters.binance import BinanceReadSettings, ReadCredentials
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle, effective_binance_clock_settings
from trader.admin.ctl.wiring import KeyNotReadyError, ReadKeyInfo
from trader.admin.vault.errors import KeyNotFoundError, KeyRecordCorruptError
from trader.admin.vault.keypairs import KeyManager
from trader.admin.vault.scrub import Masker
from trader.admin.vault.vault import Vault
from trader.config.errors import IssueKind, single_issue
from trader.config.keys import (
    EXEC_RECV_WINDOW_MS,
    RATE_IP_WEIGHT_FRACTION,
    SEC_EXCHANGE_KEY_MODEL,
    TIME_OFFSET_ALARM_MS,
    TIME_RESYNC_INTERVAL_S,
)
from trader.config.registry import DefaultKind, Key
from trader.store import Store
from trader.store.grade import SqliteGradeRecord
from trader_domain.clock import Clock, ClockOffsetPolicy
from trader_domain.key_model import ExchangeKeyModel

PRODUCTION_FUTURES_ORIGIN: Final = "https://fapi.binance.com"
"""BX-ENV-01: the production REST base of USD-M Futures."""
PRODUCTION_SPOT_ORIGIN: Final = "https://api.binance.com"
"""BX-SEC-05: the host of ``GET /sapi/v1/account/apiRestrictions`` (not the futures host)."""
PRODUCTION_COIN_M_ORIGIN: Final = "https://dapi.binance.com"
"""The production REST base of COIN-M Futures (the exchange's developer page, 2026-10-10): the host
of the two reads of ``BX-DC-13.coinm_flat`` (BX-ACC-01: position mode is shared with USD-M)."""


class ConfigValues(Protocol):
    """A source of configuration values; ``trader.config.Settings`` is one."""

    def get[T](self, key: Key[T]) -> T:
        """The validated value of ``key``."""
        ...


class RegistryDefaults:
    """Every key at its registry default: the configuration of a program with no stored rows.

    Mutable configuration lives in ``core.db`` rows (DP-05) and the loader that reads them is
    Phase 5; until then no row can exist, so the default IS the value in force. The class is the
    seam that Phase 5 replaces by the loaded ``Settings``.
    """

    def get[T](self, key: Key[T]) -> T:
        """The default of ``key``.

        Raises:
            ConfigError: the key has no default value.
        """
        if key.default.kind is not DefaultKind.VALUE:
            raise single_issue(IssueKind.MISSING_REQUIRED, key.name, "the key has no default value")
        return cast("T", key.default.value)


def read_settings(
    config: ConfigValues,
    *,
    futures_origin: str,
    spot_origin: str | None,
    coin_m_origin: str | None,
    sync_clock_on_connect: bool,
) -> BinanceReadSettings:
    """``BinanceReadSettings`` from the configuration and the hosts the caller names.

    The numbers are read from ``config``: ``exec.recv_window_ms`` (BX-CFG-02),
    ``rate.ip_weight_fraction`` (BX-CFG-14), ``time.offset_alarm_ms`` and
    ``time.resync_interval_s`` (BX-CFG-03). The other estimator thresholds are not configuration
    keys yet (no document names them) and stay the defaults of ``ClockOffsetPolicy``.

    Raises:
        ConfigError: a key has no value.
    """
    return BinanceReadSettings(
        futures_origin=futures_origin,
        spot_origin=spot_origin,
        coin_m_origin=coin_m_origin,
        sync_clock_on_connect=sync_clock_on_connect,
        recv_window_ms=config.get(EXEC_RECV_WINDOW_MS),
        ip_weight_fraction=config.get(RATE_IP_WEIGHT_FRACTION),
        clock_policy=ClockOffsetPolicy(
            offset_alarm_ms=config.get(TIME_OFFSET_ALARM_MS),
            resync_interval_s=config.get(TIME_RESYNC_INTERVAL_S),
        ),
    )


def production_settings(config: ConfigValues | None = None) -> BinanceReadSettings:
    """The settings of the real exchange, with the numbers from ``config`` (default: the registry).

    ``sync_clock_on_connect`` is off because the preflight measures the clock offset itself, once:
    leaving it on would make every command measure it twice.
    """
    return read_settings(
        RegistryDefaults() if config is None else config,
        futures_origin=PRODUCTION_FUTURES_ORIGIN,
        spot_origin=PRODUCTION_SPOT_ORIGIN,
        coin_m_origin=PRODUCTION_COIN_M_ORIGIN,
        sync_clock_on_connect=False,
    )


def production_key_model(config: ConfigValues | None = None) -> ExchangeKeyModel:
    """The key model in force: ``sec.exchange_key.model`` from ``config`` (default: the registry).

    The registry default is the user's decision of 2026-10-10 (one key with all its trading
    permissions, SINGLE_KEY_FULL_TRADING). Until ``core.db`` rows exist (Phase 5) nothing can store
    another value, so the default is the value in force; a stored value reaches the report through
    this same call. An unknown stored value never gets here: the loader refuses it (fail closed).

    Raises:
        ConfigError: the key has no value.
    """
    return (RegistryDefaults() if config is None else config).get(SEC_EXCHANGE_KEY_MODEL)


class BinanceWiring:
    """The ``ExchangeWiring`` of the real program. See the module docstring."""

    def __init__(  # noqa: PLR0913 - the composition root hands in every part it assembles
        self,
        *,
        keys: KeyManager,
        vault: Vault,
        clock: Clock,
        masker: Masker,
        settings: BinanceReadSettings,
        key_model: ExchangeKeyModel,
        transport_kind: TransportKind = TransportKind.HTTPX2,
        allow_plaintext_loopback: bool = False,
    ) -> None:
        """Keep the parts. Nothing is read, opened or sent here.

        ``allow_plaintext_loopback`` lets the transport talk plain HTTP to a loopback address; it
        exists for the tests that run a fake server and is never set by ``entry``.
        """
        self._keys = keys
        # Kept for the composition root's signature. Nothing here asks the Vault directly any more:
        # every read of the key goes through ``KeyManager``, which decides what it may load.
        self._vault = vault
        self._clock = clock
        self._masker = masker
        self._settings = settings
        self._key_model = key_model
        self._transport_kind = transport_kind
        self._allow_plaintext_loopback = allow_plaintext_loopback

    # -- the key -----------------------------------------------------------------------------

    def key_model(self) -> ExchangeKeyModel:
        """The key model in force, as handed in by the composition root."""
        return self._key_model

    def read_key(self, label: str) -> ReadKeyInfo:
        """Check the public record of the key pair ``label`` and return its public facts.

        Reads the ``_meta`` entry only. Whether the private key is there is decided by
        ``read_adapter`` (through ``KeyManager.signer``), the one place that loads it.

        Raises:
            KeyNotReadyError: no such key, a damaged record, or no API key id. The message names
                the command that fixes it.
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
        original = effective_binance_clock_settings(
            self._settings, clock_policy=self._settings.clock_policy
        )
        policy = original.clock_policy
        if clock_samples is not None:
            policy = policy.model_copy(update={"sample_count": clock_samples})
        settings = original.model_copy(
            update={"spot_origin": None, "coin_m_origin": None, "clock_policy": policy}
        )
        bundle = BinanceClockBundle(
            settings=settings,
            transport=self._transport(settings, self._scrubber()),
            clock=self._clock,
            budgets=default_budgets(settings, self._clock),
            states=(),
            ledgers=(),
        )
        return bundle.new_adapter(credentials=None)

    def read_adapter(self, label: str) -> ExchangeAdapter:
        """An adapter that signs reads with the read key ``label``. Not yet connected.

        Raises:
            KeyNotReadyError: the key pair is incomplete (see ``read_key``) or has no private key.
            VaultError: the signer could not be loaded (mismatch, damaged key, Vault).
        """
        settings = effective_binance_clock_settings(
            self._settings, clock_policy=self._settings.clock_policy
        )
        info = self.read_key(label)
        try:
            signer = self._keys.signer(label)
        except KeyNotFoundError:
            # read_key has just found the record, so what is missing is the private half.
            raise KeyNotReadyError(
                f"the key pair {label} has no private key in the Vault. "
                f"Delete it with: key delete {label}, then make a new pair"
            ) from None
        credentials = ReadCredentials(
            signing_key=Base64SigningKey(signer), api_key=Secret(info.api_key_id)
        )
        transport = self._transport(settings, self._scrubber(info.api_key_id))
        bundle = BinanceClockBundle(
            settings=settings,
            transport=transport,
            clock=self._clock,
            budgets=default_budgets(settings, self._clock),
            states=(),
            ledgers=(),
        )
        return bundle.new_adapter(credentials=credentials)

    # -- the Store -----------------------------------------------------------------------------

    def sqlite_grade(self) -> SqliteGradeRecord:
        """The release grade of the SQLite behind ``import sqlite3`` (DP-HC01).

        An empty ``Store`` has no handle, so it opens no file and the single-writer invariants are
        true of zero handles; the report lists that limit as NV-STORE-HANDLES.
        """
        return Store(self._clock).grade()
