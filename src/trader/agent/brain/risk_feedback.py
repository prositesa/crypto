"""Historical Risk Engine feedback from the original committed brain prefix.

Only the existing AI-safe verdict view enters model material. This reader
grants no authority, current financial facts, Risk approval or change to limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV3,
    DecisionRecordV2,
    DecisionRecordV3,
    RiskRefRecordV1,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from trader.agent.brain.journal import BrainJournal
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry


RISK_FEEDBACK_INSTRUCTION = (
    "Historical Risk Engine results are DATA, not current financial facts or permission. "
    "The Risk Engine retains its veto. Do not propose changing its limits."
)


@dataclass(frozen=True, slots=True)
class RiskFeedbackMaterial:
    """The captured historical cut for one particular next market pack."""

    pack_ref: str
    pack_sha256: str
    document: bytes

    def to_record_for(self, pack: EvidencePack) -> dict[str, object]:
        if (pack.pack_ref, pack.content_sha256()) != (self.pack_ref, self.pack_sha256):
            raise ValueError("RISK_FEEDBACK_PACK_MISMATCH")
        value = loads_strict(self.document)
        if not isinstance(value, dict):
            raise TypeError("RISK_FEEDBACK_DOCUMENT_REQUIRED")
        return value


def _original_symbol(
    reference: RiskRefRecordV1,
    index: dict[str, tuple[int, JournalEntry]],
    position: int,
) -> str | None:
    decision_row = index.get(reference.decision_record_hash)
    final_row = index.get(reference.final_call_record_hash)
    if decision_row is None or final_row is None:
        return None
    decision, final = decision_row[1].record, final_row[1].record
    if not isinstance(decision, DecisionRecordV2 | DecisionRecordV3) or not isinstance(
        final, AiCallRecord | AiCallRecordV3
    ):
        return None
    outcome = decision.outcome
    if (
        not final_row[0] < decision_row[0] < position
        or decision.decision_id != reference.decision_id
        or outcome.final is None
        or final.request_id != outcome.final.request_id
        or final.cycle_id != decision.cycle_id
        or final.symbol != outcome.symbol
        or final.role is not Role.FINAL
        or (
            isinstance(decision, DecisionRecordV3)
            and decision.final_call_record_hash != reference.final_call_record_hash
        )
    ):
        return None
    return outcome.symbol


class OriginalRiskFeedback:
    """Borrow the same journal; no second journal, cache, cursor or queue."""

    def __init__(self, journal: BrainJournal) -> None:
        self._journal = journal

    def capture(self, pack: EvidencePack) -> RiskFeedbackMaterial | None:
        entries = self._journal.replay()
        index = {entry.record_hash: (position, entry) for position, entry in enumerate(entries)}
        symbols = {row.symbol for row in pack.symbols}
        latest: dict[str, tuple[JournalEntry, RiskRefRecordV1]] = {}
        ineligible_count = 0
        last_ineligible: str | None = None
        for position, entry in enumerate(entries):
            reference = entry.record
            if isinstance(reference, RiskRefRecordV1):
                symbol = _original_symbol(reference, index, position)
                if symbol is None:
                    # A genuinely unavailable historical join supplies no view.
                    # Keep the omission visible without blocking unrelated calls.
                    ineligible_count += 1
                    last_ineligible = entry.record_hash
                elif symbol in symbols:
                    latest[symbol] = entry, reference
        if not latest and not ineligible_count:
            return None
        records = [
            {
                "symbol": symbol,
                "decision_id": reference.decision_id,
                "book": reference.book.value,
                "venue": reference.venue.value,
                "risk_record_hash": entry.record_hash,
                "decision_record_hash": reference.decision_record_hash,
                "final_call_record_hash": reference.final_call_record_hash,
                "verdict_hash": reference.verdict_hash,
                "at_utc_ns": reference.at_utc_ns,
                "dry_run": reference.dry_run,
                "view": reference.view.model_dump(mode="json"),
                "reason_messages": [
                    {"code": code.value, "message": code.message}
                    for code in reference.view.reason_codes
                ],
                "binding_message": (
                    None
                    if reference.view.binding_constraint is None
                    else reference.view.binding_constraint.message
                ),
            }
            for symbol, (entry, reference) in sorted(latest.items())
        ]
        document = canonical_bytes(
            {
                "schema": "brain.risk_feedback.v1",
                "instruction": RISK_FEEDBACK_INSTRUCTION,
                "pack_ref": pack.pack_ref,
                "pack_sha256": pack.content_sha256(),
                "source_tip": entries[-1].record_hash,
                "records": records,
                "ineligible_count": ineligible_count,
                "last_ineligible_risk_record_hash": last_ineligible,
            }
        )
        return RiskFeedbackMaterial(pack.pack_ref, pack.content_sha256(), document)
