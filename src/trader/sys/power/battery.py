"""FN24 ``NTC.ON_BATTERY``: the pure power-source record and its entry-block decision.

The root wrapper ``trader-ctl power on-battery|on-mains`` (called by RS9) reports a power event.
``apply_power_event`` folds it into one strict record; ``entries_blocked`` turns that record into
the one bit the risk layer needs: whether NEW ENTRIES are blocked. Exits and protection orders are
never blocked by the power source; this module does not decide them and returns nothing for them.

Nothing here reads a file, a clock, a setting or the risk state: the caller passes the current UTC
time, the boot id and ``block_after_min``. The settings key ``power.on_battery.block_after_min``
(proposed default 30, PLAN FN24) and the ``NTC.ON_BATTERY`` risk code are not registered yet, so
the threshold stays a caller parameter until they are.
"""

from enum import StrEnum
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from trader.sys.power.boot import valid_boot_id
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S

POWER_SOURCE_VERSION: Final = 1
PROPOSED_BLOCK_AFTER_MIN: Final = 30
"""PLAN FN24 proposed default of ``power.on_battery.block_after_min``; callers pass their value."""
NS_PER_MIN: Final = 60 * NS_PER_S
CLOCK_TOLERANCE_S: Final = 10
"""How far, in seconds, a recorded ``since`` may lie after the caller's ``now``.

The reporter (``trader-ctl power``) and the caller stamp from the same host UTC clock, but at
different moments: the caller may read ``now`` just before the event is recorded, and NTP may
slew or step the host clock by a few seconds. 10 s covers that and equals one FN24 heartbeat
interval, the precision the outage window already accepts; a larger gap is a backwards clock jump
and is refused. It is this module's own value: a change of the outage precision does not move it.
"""
CLOCK_TOLERANCE_NS: Final = CLOCK_TOLERANCE_S * NS_PER_S
MAX_BLOCK_AFTER_MIN: Final = 7 * 24 * 60
"""Engineering bound: a threshold beyond one week is a configuration error, not a policy."""

_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


class PowerState(StrEnum):
    ON_BATTERY = "ON_BATTERY"
    ON_MAINS = "ON_MAINS"


class PowerSourceError(ValueError):
    """The power-source record or its clock evidence cannot be trusted."""


class PowerSource(BaseModel):
    """The current power source and since when (UTC) it holds; a fact, never an authority."""

    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    v: int
    state: PowerState
    since_utc_ns: _Nat
    boot_id: str

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != POWER_SOURCE_VERSION:
            raise ValueError("version must be native integer one")
        return value

    @field_validator("state", mode="before")
    @classmethod
    def _state(cls, value: object) -> object:
        if type(value) is PowerState:
            return value
        if type(value) is not str or value not in PowerState.__members__:
            raise ValueError("state must be ON_BATTERY or ON_MAINS")
        return PowerState(value)

    @field_validator("boot_id", mode="before")
    @classmethod
    def _boot_id(cls, value: object) -> object:
        return valid_boot_id(value)

    def to_bytes(self) -> bytes:
        """The one canonical JSON byte form of this record."""
        return canonical_bytes(self.model_dump())


def decode_power_source(payload: bytes) -> PowerSource:
    """Parse exactly the canonical bytes of one record; anything else is refused."""
    if type(payload) is not bytes:
        raise TypeError("payload must be native bytes")
    try:
        record = PowerSource.model_validate(loads_strict(payload))
    except (CanonicalJsonError, ValidationError) as error:
        raise PowerSourceError("power source is not one strict versioned record") from error
    if record.to_bytes() != payload:
        raise PowerSourceError("power source is not canonical JSON")
    return record


def _now(value: object) -> int:
    if type(value) is not int or value < 0 or value > 2**63 - 1:
        raise ValueError("now_utc_ns must be a non-negative native integer")
    return value


def _source(value: object) -> PowerSource | None:
    if value is not None and type(value) is not PowerSource:
        raise TypeError("power source must be a native PowerSource or None")
    return value


def _check_since(source: PowerSource, now_utc_ns: int) -> None:
    if source.since_utc_ns > now_utc_ns + CLOCK_TOLERANCE_NS:
        raise PowerSourceError("power source since lies in the future: the clock moved backwards")


def apply_power_event(
    previous: PowerSource | None,
    event: PowerState,
    *,
    now_utc_ns: int,
    boot_id: str,
) -> PowerSource:
    """Fold one reported event into the record; a repeated event keeps the original ``since``.

    A repeated ``ON_BATTERY`` therefore never resets the block timer, and ``ON_MAINS`` ends the
    battery interval. The boot id is the reporter's current boot; a reboot while on battery keeps
    the battery interval (UTC stays comparable across boots). A recorded ``since`` later than
    ``now_utc_ns`` beyond ``CLOCK_TOLERANCE_NS`` is refused, never silently accepted.
    """
    prior = _source(previous)
    if type(event) is not PowerState:
        raise TypeError("event must be a native PowerState")
    now = _now(now_utc_ns)
    boot = valid_boot_id(boot_id)
    if prior is not None:
        _check_since(prior, now)
        if prior.state is event:
            return PowerSource(
                v=POWER_SOURCE_VERSION, state=event, since_utc_ns=prior.since_utc_ns, boot_id=boot
            )
    return PowerSource(v=POWER_SOURCE_VERSION, state=event, since_utc_ns=now, boot_id=boot)


def entries_blocked(source: PowerSource | None, *, now_utc_ns: int, block_after_min: int) -> bool:
    """True only when NEW ENTRIES are blocked: ``block_after_min`` whole minutes on battery.

    Exits and protection orders are never blocked by the power source; this returns only the
    entry-block bit. ``block_after_min`` is the caller's ``power.on_battery.block_after_min``
    (proposed default ``PROPOSED_BLOCK_AFTER_MIN`` = 30). A ``since`` later than ``now_utc_ns``
    beyond ``CLOCK_TOLERANCE_NS`` is refused; within the tolerance it counts as zero elapsed time.
    """
    current = _source(source)
    now = _now(now_utc_ns)
    if (
        type(block_after_min) is not int
        or block_after_min < 0
        or block_after_min > MAX_BLOCK_AFTER_MIN
    ):
        raise ValueError("block_after_min must be a native integer within [0, one week]")
    if current is None:
        return False
    _check_since(current, now)
    if current.state is not PowerState.ON_BATTERY:
        return False
    elapsed = max(0, now - current.since_utc_ns)
    return elapsed >= block_after_min * NS_PER_MIN
