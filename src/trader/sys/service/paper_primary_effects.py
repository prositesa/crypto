"""Native PAPER PRIMARY effect receiver calculation over ONE caller-held Writer FULL.

Store level only. This module opens no transaction, owns no Writer, Source, actor or
startup step, and it is not wired into the Service. The later native store operation (its
own lease) must call it inside its original FULL after its own owner, task, machine and
deadline fences; until then it is callable from that boundary and from tests only.

The receiver supplies only each debt's IDENTITY. Whether an effect is discharged is
re-derived by the journal from durable facts; this module never forms a result, verdict or
witness and never turns a typed refusal into a completion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.repos.base import RepositoryError
from trader.store.repos.paper_risk import (
    PaperPrimaryEffectRefusedError,
    PaperRiskPublication,
    PaperRiskRepository,
)
from trader.sys.service.paper_financial_source import NativePaperPrimaryReceiver

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_machine import EffectKind


__all__ = [
    "NativePaperPrimaryReceiver",
    "PaperPrimaryEffectReceipt",
    "PaperPrimaryEffectRefusal",
    "complete_primary_effects_pending",
]


@dataclass(frozen=True, slots=True)
class PaperPrimaryEffectRefusal:
    """Typed DATA: this debt stays pending because one of its effects was not discharged."""

    publication_id: str
    dispatch_key: DispatchKey
    saved_sequence: int
    event_ordinal: int
    effect_index: int
    kind: EffectKind
    code: str


@dataclass(frozen=True, slots=True)
class PaperPrimaryEffectReceipt:
    """What ONE pending FULL holds; durable only after the caller's COMMIT is observed."""

    completed: tuple[tuple[str, str], ...]
    refusals: tuple[PaperPrimaryEffectRefusal, ...]
    deferred: int = 0


def complete_primary_effects_pending(
    journal: PaperRiskRepository, writer: WriterConnection, current: PaperRiskPublication
) -> PaperPrimaryEffectReceipt:
    """Offer every currently pending debt identity to the journal in the caller's FULL.

    ``completed`` pairs each debt publication id with its completion row id. A refused debt
    is reported and left untouched; it never blocks another debt, because the journal's
    enumerator and every discharge rule read one debt's own publication only.
    """
    if type(journal) is not PaperRiskRepository or type(current) is not PaperRiskPublication:
        raise RepositoryError("PAPER_PRIMARY_EFFECT_ORIGINAL_JOURNAL_REQUIRED")
    if not writer.transaction_active:
        raise RepositoryError("PAPER_PRIMARY_EFFECT_COMPLETION_CALLER_FULL_REQUIRED")
    completed: list[tuple[str, str]] = []
    refusals: list[PaperPrimaryEffectRefusal] = []
    deferred = 0
    for debt in journal.primary_effects_pending(writer, current):
        writer.check_read_budget()
        if journal.primary_debt_format(writer, debt.publication_id) == (
            "trader.native-paper-primary-query.v1"
        ):
            # QUERY debts belong to their original same-FULL V2 publisher. The
            # stage-1 observed receiver never treats them as observed V1 DATA.
            deferred += 1
            continue
        try:
            completion_id = journal.complete_primary_effect_pending(
                writer,
                current,
                publication_id=debt.publication_id,
                dispatch_key=debt.dispatch_key,
                saved_sequence=debt.saved_sequence,
                event_ordinal=debt.event_ordinal,
            )
        except PaperPrimaryEffectRefusedError as refusal:
            refusals.append(
                PaperPrimaryEffectRefusal(
                    debt.publication_id,
                    debt.dispatch_key,
                    debt.saved_sequence,
                    debt.event_ordinal,
                    refusal.effect_index,
                    refusal.kind,
                    refusal.code,
                )
            )
        else:
            completed.append((debt.publication_id, completion_id))
    writer.check_read_budget()
    return PaperPrimaryEffectReceipt(tuple(completed), tuple(refusals), deferred)
