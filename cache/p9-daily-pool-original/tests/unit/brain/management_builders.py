"""Synthetic explicit MANAGEMENT fixtures, never account/position authority."""

from decimal import Decimal

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_management import (
    ManagementPack,
    ManagementPositionV1,
    management_pack_of,
    management_scope_of,
    unknown_management_history,
    unknown_management_present,
)
from trader_domain.brain_management_context import management_system_text
from trader_domain.brain_records import ManagementReviewRecord
from trader_domain.brain_wire import CallPurpose, ManagementCallRequest, request_sha256
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

TRADE = "trd_" + "0" * 26
PROVIDER = ProviderId.CLAUDE_CLI
AS_OF_NS = 1000
DEADLINE_NS = 10000


def management_position(**changes: object) -> ManagementPositionV1:
    fields: dict[str, object] = {
        "trade_ref": TRADE,
        "state_ver": 7,
        "instrument": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "side": PositionDirection.LONG,
        "quantity": Decimal(2),
        "current_stop": Decimal(90),
        "history": unknown_management_history(),
        "present": unknown_management_present(),
    }
    fields.update(changes)
    return ManagementPositionV1.model_validate(fields, strict=True)


def management_pack(
    *,
    book: RiskBook = RiskBook.PAPER,
    producer_ref: str = "p6:position-owner",
    evidence_ref: str = "position:FULL:17",
    as_of_ns: int = AS_OF_NS,
    positions: tuple[ManagementPositionV1, ...] | None = None,
) -> ManagementPack:
    return management_pack_of(
        book=book,
        producer_ref=producer_ref,
        evidence_ref=evidence_ref,
        as_of_ns=as_of_ns,
        positions=(management_position(),) if positions is None else positions,
    )


def management_request(
    pack: ManagementPack | None = None, **changes: object
) -> ManagementCallRequest:
    actual = management_pack() if pack is None else pack
    scope = management_scope_of(
        actual, original_request_ref="recover:17:review:1", deadline_utc_ns=DEADLINE_NS
    )
    fields: dict[str, object] = {
        "request_id": management_request_id_of(scope.review_id, PROVIDER),
        "cycle_id": scope.review_id,
        "role": Role.FINAL,
        "purpose": CallPurpose.DECISION,
        "output_schema_id": "review.v2",
        "pack_sha256": actual.pack_sha256,
        "pack_ref": actual.pack_ref,
        "system_text": management_system_text(actual.pack_ref),
        "user_text": actual.document.decode("ascii"),
        "model_id": "claude-sonnet-4-5",
        "account_id": "acc_" + "0" * 26,
        "deadline_utc_ns": DEADLINE_NS,
        "scope_kind": "MANAGEMENT",
        "scope": scope,
    }
    fields.update(changes)
    return ManagementCallRequest.model_validate(fields, strict=True)


def management_review_record() -> ManagementReviewRecord:
    request = management_request()
    return ManagementReviewRecord(
        at_utc_ns=2000,
        request_id=request.request_id,
        provider_id=PROVIDER,
        account_id=request.account_id,
        model_id=request.model_id,
        attempt=0,
        scope=request.scope,
        pack_document=request.user_text,
        request_sha256=request_sha256(request),
    )


def management_reply(pack_ref: str, *, action: str = "RE_STUDY", version: int = 7) -> str:
    return canonical_bytes(
        {
            "schema": "review.v2",
            "pack_ref": pack_ref,
            "positions": [
                {
                    "trade_ref": TRADE,
                    "state_ver": version,
                    "action": action,
                    "reduce_fraction": "0.25" if action == "REDUCE" else "0",
                    "stop_price": "95" if action == "TIGHTEN_STOP" else "NONE",
                    "trail_callback_pct": "NONE",
                    "reason": "THESIS_INVALIDATED",
                    "data_used": [],
                }
            ],
        }
    ).decode("ascii")
