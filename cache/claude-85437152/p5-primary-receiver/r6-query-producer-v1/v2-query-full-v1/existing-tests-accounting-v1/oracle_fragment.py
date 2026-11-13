def read_pre_query(writer: WriterConnection) -> tuple[DebtRows, bytes, int]:
    with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
        case.paper._sync(writer, case.paper._financial_scopes)
        journal, cut = case.paper._risk, case.paper._financial_cut
        assert journal is not None
        assert cut is not None
        current = journal._publication
        assert current is not None
        assert journal.verified_queries(writer, key) == ()
        pending = journal.primary_effects_pending(writer, current)
        tail = writer.query("SELECT max(seq) FROM event_outbox")[0][0]
        assert type(tail) is int
        rows = tuple((debt, journal._event(writer, debt.publication_id)) for debt in pending)
        return rows, encode_financial(cut), tail


def check_committed_effects(writer: WriterConnection) -> frozenset[str]:
    with writer.read_budget(case.paper._primary_read_check(writer, deadline)):
        case.paper._sync(writer, case.paper._financial_scopes)
        journal, cut = case.paper._risk, case.paper._financial_cut
        assert journal is not None
        assert cut is not None
        assert encode_financial(cut) == pre_financial
        queries = journal.verified_queries(writer, key)
        assert len(queries) == 1
        actual_query = queries[0]
        value = PaperRiskEvent.from_bytes(actual_query.payload_json)
        assert value.plan_origin_json is not None
        origin = native_paper._primary_query_data(value.plan_origin_json)
        assert origin["effects_json"] == "[]"  # This original ACKED read creates no new debt.
        assert value.order_json is not None
        order = TypeAdapter(OrderRecord).validate_json(value.order_json, strict=True)
        assert order.state is OrderState.ACKED
        expected = expected_completions(queries)
        added: list[OutboxEvent] = []
        for raw in writer.query(
            "SELECT event_id FROM event_outbox WHERE seq>? ORDER BY seq", (pre_tail,)
        ):
            assert type(raw[0]) is str
            added.append(journal._event(writer, raw[0]))
        assert len(added) == 1 + len(expected)
        assert added[0] == actual_query.event
        observed: dict[str, PaperPrimaryEffectCompletionV2] = {}
        for row in added[1:]:
            assert row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND
            completion = PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload))
            assert completion.publication_id not in observed
            observed[completion.publication_id] = completion
        assert observed == expected
        return frozenset(expected)


def expected_completions(
    queries: tuple[VerifiedPrimaryQuery, ...],
) -> dict[str, PaperPrimaryEffectCompletionV2]:
    # Expected IDs come from BEFORE the write, with original own-H1 STEP/Q math.
    # No completion count, completed-index verdict or after-pending set feeds it.
    supported = {
        EffectKind.RELEASE_RESERVATION, EffectKind.RELEASE_UNFILLED,
        EffectKind.KEEP_RESERVATION, EffectKind.VERIFY_ORDER, EffectKind.FREEZE_ENTRY,
    }
    expected: dict[str, PaperPrimaryEffectCompletionV2] = {}
    for debt, event in pre_rows:
        if debt.dispatch_key != key or any(effect.kind not in supported for effect in debt.effects):
            continue
        try:
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            completion = derive_primary_effect_completion_v2(
                event.event_id, event.audit_sequence, value,
                debt=event, queries=queries, protection=None,
            )
        except PaperPrimaryEffectRefusedError:
            continue  # Unsupported own H1 facts retain the WHOLE original debt.
        expected[debt.publication_id] = completion
    assert expected  # Genuine eligible predebt must not silently become an empty oracle.
    return expected
