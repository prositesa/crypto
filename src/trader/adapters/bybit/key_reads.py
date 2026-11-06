"""MV9: the Bybit signed key and account reads, judged by the MV2 verdicts.

Owner document: .cache/mv-design/PLAN.md task MV9 ("Key reads: GET /v5/user/query-api gives
    KeyPermissions; GET /v5/account/info gives unifiedMarginStatus 5 or 6 and marginMode; position
    mode comes from /v5/position/list (positionIdx)"; "Must NOT: hold a secret outside core's vault
    path; add a write path") and task MV2 (``trader_domain.venue_keys``: judge_bybit,
    bybit_account_modes).
Filled in: multi-venue task MV9 (the read and parse half; the signing lives in the SafeBox, SI4
    ``trader_safebox/sign/bybit.py``, and core is keyless under P5 AMENDMENT 5).

The reads go through gate.read (the exact READ row BY-R-QUERY-API and the /v5/account/ and
/v5/position/ prefixes). A failed or malformed read is no fact: its result carries the read's
outcome and no verdict, and UNKNOWN is never PASS (MV2).
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Final

from trader.adapters.base.gate_read import GateReader, SignedReads
from trader.adapters.base.read_parse import ReadShapeError, mapping, rows
from trader.adapters.bybit.recon_reads import (
    CATEGORY,
    POSITIONS,
    SEGMENT,
    SETTLE_COIN,
    classify_bybit_answer,
)
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.venue_keys import (
    AccountModeCheck,
    BybitAccountFacts,
    BybitKeyFacts,
    KeyPermissions,
    PermissionGroup,
    bybit_account_modes,
    judge_bybit,
)
from trader_domain.venues import VenueId

QUERY_API: Final = "BY-R-QUERY-API"
"""The exact READ row of the allow-list (GET /v5/user/query-api), named by its id."""
ACCOUNT_INFO: Final = "/v5/account/info"
RULE_SHAPE: Final = "read:shape"
_EXPIRY_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
_NO_EXPIRY: Final = datetime(1970, 1, 1, tzinfo=UTC)


def _shape() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.INDETERMINATE, RULE_SHAPE)


def _optional_int(row: Mapping[str, object], name: str) -> int | None:
    value = row.get(name)
    if value is None:
        return None
    if type(value) is not int:
        raise ReadShapeError(name)
    return value


def _expiry_ms(row: Mapping[str, object]) -> int | None:
    value = row.get("expiredAt")
    if value is None or value == "":
        return None
    if type(value) is not str:
        raise ReadShapeError("expiredAt")
    try:
        moment = datetime.strptime(value, _EXPIRY_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        raise ReadShapeError("expiredAt") from None
    if moment == _NO_EXPIRY:
        # Bybit's own "no expiry" form: the IP-bound key of the official example (user/apikey-info,
        # Response Example) shows expiredAt at the Unix epoch and deadlineDay -2. It is never 0
        # (BybitKeyFacts), or judge_bybit would fail every IP-bound key as KEY_EXPIRED.
        return None
    return int(moment.timestamp()) * 1000


def key_facts(result: Mapping[str, object], *, as_of_ms: int) -> BybitKeyFacts:
    """``query-api``'s result as the MV2 facts (None where Bybit reports nothing)."""
    groups = result.get("permissions")
    permissions: tuple[PermissionGroup, ...] | None = None
    if groups is not None:
        found = mapping(groups)
        if any(
            not isinstance(granted, list) or any(type(item) is not str for item in granted)
            for granted in found.values()
        ):
            raise ReadShapeError("permissions")
        permissions = tuple(
            PermissionGroup(name=name, granted=tuple(granted))  # type: ignore[arg-type]
            for name, granted in sorted(found.items())
        )
    ips = result.get("ips")
    if ips is not None and (not isinstance(ips, list) or any(type(ip) is not str for ip in ips)):
        raise ReadShapeError("ips")
    fix = result.get("isFixApi")
    if fix is not None and type(fix) is not bool:
        raise ReadShapeError("isFixApi")
    return BybitKeyFacts(
        read_only=_optional_int(result, "readOnly"),
        permissions=permissions,
        ips=None if ips is None else tuple(ips),
        is_fix_api=fix,
        uta=_optional_int(result, "uta"),
        expired_at_ms=_expiry_ms(result),
        deadline_day=_optional_int(result, "deadlineDay"),
        as_of_ms=as_of_ms,
    )


class BybitKeyReads:
    """The signed key and account reads of one Bybit account."""

    def __init__(self, reader: GateReader | None) -> None:
        self._reads = SignedReads(
            reader, venue=VenueId.BYBIT, segment=SEGMENT.value, classify=classify_bybit_answer
        )

    async def key_permissions(
        self, *, as_of_ms: int, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, KeyPermissions | None]:
        """The MV2 verdict of the key (query-api), or the failed read and no verdict."""
        answer = await self._reads.get(QUERY_API, {}, deadline_ns=deadline_ns)
        if answer.payload is None:
            return answer.outcome, None
        try:
            facts = key_facts(mapping(answer.payload.get("result")), as_of_ms=as_of_ms)
        except (ReadShapeError, ValueError):
            return _shape(), None
        return answer.outcome, judge_bybit(facts)

    async def margin_facts(
        self, *, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, BybitAccountFacts | None]:
        return await read_margin_facts(self._reads, deadline_ns=deadline_ns)

    async def account_modes(
        self, *, trading_locked: bool | None, deadline_ns: int
    ) -> tuple[ClassifiedOutcome, AccountModeCheck | None]:
        """The account's modes and its one-time setup (account/info + position/list)."""
        info = await self._reads.get(ACCOUNT_INFO, {}, deadline_ns=deadline_ns)
        if info.payload is None:
            return info.outcome, None
        positions = await self._reads.get(
            POSITIONS, {"category": CATEGORY, "settleCoin": SETTLE_COIN}, deadline_ns=deadline_ns
        )
        if positions.payload is None:
            return positions.outcome, None
        try:
            facts = account_facts(info.payload, positions.payload)
        except (ReadShapeError, ValueError):
            return _shape(), None
        return info.outcome, bybit_account_modes(facts, trading_locked=trading_locked)


def account_facts(
    info: Mapping[str, object], positions: Mapping[str, object] | None
) -> BybitAccountFacts:
    """Actual account/info modes; position indices only when a position payload was read."""
    result = mapping(info.get("result"))
    margin_mode = result.get("marginMode")
    if margin_mode is not None and type(margin_mode) is not str:
        raise ReadShapeError("marginMode")
    indices: tuple[int, ...] | None = None
    if positions is not None:
        observed: list[int] = []
        for row in rows(mapping(positions.get("result")).get("list")):
            index = _optional_int(row, "positionIdx")
            if index is None:
                raise ReadShapeError("positionIdx")
            observed.append(index)
        indices = tuple(observed)
    return BybitAccountFacts(
        unified_margin_status=_optional_int(result, "unifiedMarginStatus"),
        margin_mode=margin_mode,
        position_indices=indices,
    )


async def read_margin_facts(
    reads: SignedReads, *, deadline_ns: int
) -> tuple[ClassifiedOutcome, BybitAccountFacts | None]:
    """Fresh account/info through the caller's same signed reader; no position facts invented."""
    info = await reads.get(ACCOUNT_INFO, {}, deadline_ns=deadline_ns)
    if info.payload is None:
        return info.outcome, None
    try:
        facts = account_facts(info.payload, None)
    except (ReadShapeError, ValueError):
        return _shape(), None
    return info.outcome, facts
