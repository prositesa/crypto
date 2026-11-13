"""New internal version dispatch DATA; source candidate assembly fragment only."""

type _PrimaryEffectCompletionValue = PaperPrimaryEffectCompletion | PaperPrimaryEffectCompletionV2


def _check_primary_effect_completion_version(
    row: OutboxEvent,
    debt: OutboxEvent,
    anchor: object,
    payload: object,
    *,
    queries: tuple[VerifiedPrimaryQuery, ...],
    head_sequence: int,
) -> _PrimaryEffectCompletionValue:
    if type(row) is not OutboxEvent:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    if row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_KIND:
        return check_primary_effect_completion(
            row, debt, anchor, payload, head_sequence=head_sequence
        )
    if row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
        return check_primary_effect_completion_v2(
            row, debt, anchor, payload,
            queries=queries, protection=None, head_sequence=head_sequence,
        )
    raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_KIND_CHANGED")

