from pathlib import Path
E = Path(__file__).parent
p = E / 'V2_SECTION.py'
s = p.read_text(encoding='utf-8')
start = s.index('    rows: list[dict[str, object]] = []\n', s.index('def derive_primary_effect_completion_v2'))
end = s.index('    key = pending.dispatch_key\n', start)
body = s[start:end]
loop = body[body.index('        if effect.kind in _RESERVATION_EFFECTS:'):]
loop = '\n'.join(line[4:] for line in loop.splitlines()) + '\n'
loop = loop.replace('rows.append(_primary_effect_discharge(\n', 'return _primary_effect_discharge(\n').replace('index, effect\n            ))', 'index, effect\n        )')
loop = loop.replace('rows.append({\n', 'return {\n').replace('            })', '        }')
loop = loop.replace('rows.append({"rule": "E2_QUERY_STABLE", "first_query_id": stable[0].row.event_id, "second_query_id": stable[1].row.event_id})', 'return {"rule": "E2_QUERY_STABLE", "first_query_id": stable[0].row.event_id, "second_query_id": stable[1].row.event_id}')
helper = '''def _primary_effect_discharge_v2(
    event_id: str, value: PaperRiskEvent, origin: dict[str, Any], index: int,
    effect: OrderEffect, debt: OutboxEvent, checked: tuple[_CompletionQueryData, ...],
    *, query_origin: bool, stable_kinds: set[EffectKind],
    stable: tuple[_CompletionQueryData, _CompletionQueryData] | None,
) -> dict[str, object]:
    def refused() -> PaperPrimaryEffectRefusedError:
        return PaperPrimaryEffectRefusedError(
            "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE", event_id, index, effect.kind
        )

''' + loop + '\n\n'
s = s[:start] + '''    rows = [
        _primary_effect_discharge_v2(
            event_id, value, origin, index, effect, debt, checked,
            query_origin=query_origin, stable_kinds=stable_kinds, stable=stable,
        )
        for index, effect in enumerate(effects)
    ]
''' + s[end:]
s = s.replace('def derive_primary_effect_completion_v2(', helper + 'def derive_primary_effect_completion_v2(', 1)
s = s.replace('    publication = _completion_v2_publication(debt)\n', '    del protection  # Reserved DATA is never a checkpoint verdict or a callback.\n    publication = _completion_v2_publication(debt)\n', 1)
s = s.replace('        if query.row.sequence == debt.sequence or query.row.event_id == debt.event_id:\n            if query.row != debt:\n                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_DEBT_QUERY_CHANGED")', '        if (query.row.sequence == debt.sequence or query.row.event_id == debt.event_id) and query.row != debt:\n            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_DEBT_QUERY_CHANGED")')
s = s.replace('    try:\n        # Validate the whole supplied index', '    publication = _completion_v2_publication(debt)\n    if publication.dispatch_json is None:\n        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")\n    try:\n        # Validate the whole supplied index')
s = s.replace('        publication = _completion_v2_publication(debt)\n        if publication.dispatch_json is None:\n            raise ValueError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")\n', '')
p.write_text(s, encoding='utf-8', newline='\n')
