"""Conditional FIRE data inside the existing native PAPER plan-origin envelope.

The financial payload is preserved for its original validator. The v3 adds
the exact pending lifecycle batch, which the original Writer must CAS in TX1.
Existing v2 management metadata is retained byte for byte when present.
Encoding this DATA creates no authority, admission, transaction or receipt.
"""

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.plan_records import PendingPlanFire
from trader_domain.risk_intent import RiskBook, TradeIntent

ORIGIN_V1 = "trader.native-plan-origin.v1"
ORIGIN_V2 = "trader.native-plan-origin.v2"
ORIGIN_V3 = "trader.native-plan-origin.v3"
_FIRE_FIELD = "pending_plan_fire_json"
_MANAGEMENT_FIELD = "management_entry_json"
_V1_FIELDS = frozenset(
    {"format", "approval_json", "spec_json", "facts_json", "request_json", "record_json"}
)


def _origin(raw: bytes) -> dict[str, object]:
    row = loads_strict(raw)
    if not isinstance(row, dict) or canonical_bytes(row) != raw:
        raise ValueError("native plan origin must be a canonical object")
    version, fields = row.get("format"), frozenset(row)
    valid = (
        (version == ORIGIN_V1 and fields == _V1_FIELDS)
        or (version == ORIGIN_V2 and fields == _V1_FIELDS | {_MANAGEMENT_FIELD})
        or (
            version == ORIGIN_V3
            and fields
            in (
                _V1_FIELDS | {_FIRE_FIELD},
                _V1_FIELDS | {_FIRE_FIELD, _MANAGEMENT_FIELD},
            )
        )
    )
    if not valid:
        raise ValueError("native plan origin has an unsupported shape")
    if not all(isinstance(value, str) for value in row.values()):
        raise ValueError("native plan origin fields must preserve canonical JSON text")
    return row


def split_plan_origin(raw: bytes) -> tuple[bytes, PendingPlanFire | None]:
    """Return the unchanged legacy projection and the validated conditional batch."""
    row = _origin(raw)
    if row["format"] != ORIGIN_V3:
        return raw, None
    text = row.pop(_FIRE_FIELD)
    if not isinstance(text, str):
        raise TypeError("conditional fire must be canonical JSON text")
    encoded = text.encode("ascii")
    batch = PendingPlanFire.from_bytes(encoded)
    if batch.canonical_bytes() != encoded:
        raise ValueError("conditional fire must preserve its canonical bytes")
    row["format"] = ORIGIN_V2 if _MANAGEMENT_FIELD in row else ORIGIN_V1
    return canonical_bytes(row), batch


def financial_plan_origin(raw: bytes) -> bytes:
    """Six-field projection only; never replace the stored full envelope with it.

    Management readers retain their original metadata through split_plan_origin;
    their own validator remains responsible for its historical settings contract.
    """
    legacy, _batch = split_plan_origin(raw)
    row = _origin(legacy)
    row.pop(_MANAGEMENT_FIELD, None)
    row["format"] = ORIGIN_V1
    return canonical_bytes(row)


def validate_plan_fire(
    batch: PendingPlanFire, intent: TradeIntent, dispatch: DispatchRecord
) -> None:
    """Bind the batch to the real operation; the native caller still checks currentness."""
    if (
        batch.intent != intent
        or batch.plan_id != intent.plan_id
        or batch.primary.not_after_utc_ns != intent.not_after_utc_ns
        or intent.book is not RiskBook.PAPER
        or dispatch.scope.book is not intent.book
        or dispatch.key.intent_id != intent.intent_id
        or dispatch.key.purpose is not DispatchPurpose.PRIMARY
        or dispatch.reduce_only
        or dispatch.instrument != intent.instrument_key
    ):
        raise ValueError("conditional FIRE does not match the original PAPER operation")


def bind_plan_origin(
    raw: bytes, batch: PendingPlanFire, *, intent: TradeIntent, dispatch: DispatchRecord
) -> bytes:
    """Add one batch to the original envelope without rebuilding its financial models."""
    validate_plan_fire(batch, intent, dispatch)
    legacy, prior = split_plan_origin(raw)
    if prior is not None:
        if prior != batch:
            raise ValueError("native plan origin already retains a different FIRE")
        return raw
    row = _origin(legacy)
    stored = row["record_json"]
    if not isinstance(stored, str) or canonical_bytes(
        loads_strict(stored.encode("ascii"))
    ) != canonical_bytes(dispatch.body()):
        raise ValueError("native plan origin retains a different dispatch")
    row["format"] = ORIGIN_V3
    row[_FIRE_FIELD] = batch.canonical_bytes().decode("ascii")
    return canonical_bytes(row)
