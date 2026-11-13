"""Preserve refused MODEL draft, then use genuine V2 + distinct MODEL V1 domain.

Observed H1 and QUERY V2 cannot BOTH derive for one publication by the accepted
pure V2 guard. Never weaken it to fabricate a cross-version duplicate positive.
"""
from pathlib import Path
import hashlib
import json

e = Path(__file__).parent
p = e / "candidate/tests/unit/store/test_paper_primary_effect_completion_v2_full.py"
s = p.read_text(encoding="utf-8")
(e / "MODEL_SQL_PREPARATION_REFUSED.py").write_text(s, encoding="utf-8")
start = s.index('@pytest.mark.parametrize("first_version"')
s = s[:start] + '''def _mixed_model_versions(
    case: InitialCase, writer: WriterConnection, real_row: OutboxEvent, deadline: int
) -> None:
    """MODEL SQL joins one H1/V1 debt to the actual distinct E2/V2 debt domain.

    No MODEL row is replayed or trusted as native history; every insertion rolls
    back. A valid same-publication cross-version duplicate is unreachable because
    the original V2 rule refuses observed all-H1; test that exact refusal too.
    """
    journal = case.paper._risk
    assert journal is not None
    value, _coordinates = model_cases._product_completion(model_cases._model_sent_prefix())
    abort = _OriginalFullAbortError()
    with pytest.raises(_OriginalFullAbortError) as caught:
        _insert_mixed_model(case, writer, real_row, deadline, value, abort)
    assert caught.value is abort


def _insert_mixed_model(
    case: InitialCase, writer: WriterConnection, real_row: OutboxEvent,
    deadline: int, value: PaperRiskEvent, abort: _OriginalFullAbortError,
) -> None:
    journal = case.paper._risk
    assert journal is not None
    owner = case.paper.owner
    indexed = dict(journal._effect_index), journal._effect_index_after
    with writer.transaction():
        payload = loads_strict(value.to_bytes())
        anchor = AuditLog(writer, owner.clock).append_pending(
            "PAPER_RISK_PUBLICATION", payload, journal.context
        )
        publication = outbox_pending(
            writer, owner.clock, journal.context, PAPER_RISK_EVENT_KIND, payload, anchor.sequence
        )
        debt = journal._event(writer, publication)
        v1 = derive_primary_effect_completion(publication, debt.audit_sequence, value)
        payload = loads_strict(v1.to_bytes())
        anchor = AuditLog(writer, owner.clock).append_pending(
            PAPER_PRIMARY_EFFECT_COMPLETION_ACTION, payload, journal.context
        )
        row_id = outbox_pending(
            writer, owner.clock, journal.context, PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
            payload, anchor.sequence,
        )
        with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
            verified = journal._primary_effect_completions(writer, debt)
            assert verified[publication][0].event_id == row_id
            assert verified[publication][1] == v1
            genuine_id = real_row.payload["publication_id"]
            assert type(genuine_id) is str
            assert verified[genuine_id][0] == real_row
            with pytest.raises(AuditIntegrityError, match=r"^PAPER_PRIMARY_EFFECT_OBSERVED_V1_REQUIRED$"):
                derive_primary_effect_completion_v2(
                    publication, debt.audit_sequence, value, debt=debt, queries=(), protection=None
                )
        assert (journal._effect_index, journal._effect_index_after) == indexed
        raise abort
'''
s = s.replace("from trader.store.migrate import paper_database_settings\n", "").replace("from trader.store.repos.paper import PaperRepository\n", "").replace("from trader.store.writer_thread import WriterThread\n", "").replace("from trader_domain.clock import SystemClock\n", "").replace("    from pathlib import Path\n", "")
s = s.replace("    PaperRiskRepository,\n", "    PaperRiskRepository,\n    PaperRiskEvent,\n")
needle = "            assert await physical_census(case) == physical\n"
assert s.count(needle) == 1
s = s.replace(needle, '''            await case.paper.owner.run(
                lambda writer: _mixed_model_versions(case, writer, rows[0], deadline)
            )
''' + needle, 1)
p.write_text(s, encoding="utf-8")
(e / "MODEL_SQL_PREPARATION_REFUSED.json").write_text(json.dumps({
    "status": "UNQUALIFIED_DRAFT_REFUSED_BEFORE_ANY_RUNTIME",
    "draft_sha256": hashlib.sha256((e / "MODEL_SQL_PREPARATION_REFUSED.py").read_bytes()).hexdigest(),
    "cause": "Original derive_v2 lines1734-1736 explicitly refuse observed all-H1 as OBSERVED_V1_REQUIRED; do not invent two valid versions for same publication.",
    "replacement": "Actual committed V2 + distinct H1 MODEL/V1 within rollback; exact original V2 refusal separately; genuine same-version duplicate remains causal shared-domain guard.",
}, indent=2) + "\n", encoding="utf-8")
