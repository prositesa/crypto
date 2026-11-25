"""Root-approved B33 test-contract proposals only, no product execution."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='f58ae3cadc809f6586c96d9dd856d0670b557c0f'
paths=['tests/unit/risk/test_market_source_event_cost.py',
       'tests/unit/service/test_binance_capabilities.py',
       'tests/unit/service/test_native_paper_contract_prices.py',
       'tests/unit/service/test_native_paper_service.py',
       'tests/unit/service/test_native_paper_system_journal.py',
       'tests/unit/service/test_native_store_operating.py']
changes={}

def replace_once(text,old,new):
    assert text.count(old)==1,old[:100]
    return text.replace(old,new)

def remove_function(text,name):
    node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name==name)
    lines=text.splitlines(keepends=True)
    start=min([node.lineno]+[n.lineno for n in node.decorator_list])-1
    end=node.end_lineno
    assert end is not None
    while end<len(lines) and not lines[end].strip():end+=1
    removed=''.join(lines[start:end])
    return ''.join(lines[:start]+lines[end:]),removed

for relative in paths:
    before=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==before
    text=before.decode('utf-8')
    record={'before_sha256':hashlib.sha256(before).hexdigest()}
    if relative.endswith('test_market_source_event_cost.py'):
        text=replace_once(text,'''# (measured, Docker leg A, DIAG-S01B-98098643-A: 145 and 427; with the strict copies they were
# 535 and 1603 (DIAG-S01-MUTCAS-A), with the fences 884 and 2647).
TOP_STARTS = 145
MARK_STARTS = 427
''','''# Historical DIAG-S01B-98098643-A counted 145 and 427 (535/1603 with strict copies;
# 884/2647 with the cancelled fences). Actual c1af B33 now counts 146 and 430:
# the invalidation dispatch in _publish adds one generator start per completed
# instrument row, one per top and three per array. All typed/copy/hash counts stay.
# This is a deterministic source-count update, not an isolated timing gain.
TOP_STARTS = 146
MARK_STARTS = 430
''')
        record['scopes']=['TOP_STARTS','MARK_STARTS','adjacent measured-count comments']
    elif relative.endswith('test_binance_capabilities.py'):
        name='test_plan_original_held_result_cannot_be_borrowed_by_equal_or_replaced_data'
        text,removed=remove_function(text,name)
        record.update(scopes=[name],retired_cases=4,removed_sha256=hashlib.sha256(removed.encode()).hexdigest(),reason='SIMPLIFY-SELF-TAMPER-FENCES-20261119: in-process approval/result/owner/method substitution; includes2 formerly GREEN cases')
    elif relative.endswith('test_native_store_operating.py'):
        name='test_original_per_use_guard_refuses_a_later_store_replacement'
        text,removed=remove_function(text,name)
        record.update(scopes=[name],retired_cases=1,removed_sha256=hashlib.sha256(removed.encode()).hexdigest(),reason='SIMPLIFY-SELF-TAMPER-FENCES-20261119: private reader Store slot replaced with object; original real foreignStore/clock/SQL facts tests held')
    elif relative.endswith('test_native_paper_service.py'):
        text=replace_once(text,'["open_paper", "load", "__init__"]','["open_paper", "load_native_flat_financial_source", "__init__"]')
        record['scopes']=['test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph']
    elif relative.endswith('test_native_paper_contract_prices.py'):
        old_name='_series_pass_unbinds_the_served_price'
        new_name='_series_pass_keeps_the_served_price'
        assert text.count(old_name)==2
        text=text.replace(old_name,new_name)
        old='''    """A real M1 series pass replaces the Root's row while the served price is still held.

    The peer resends the held closed bar with another close and the held raw E, so the
    store replaces (or, after a minute boundary, adds) the bar and publishes the M1 series
    pass, and its contract-price stage is not newer and installs nothing. The series pass
    carries the store's held price, which has no serving connection; the held witness is the
    connection-attributed price the earlier contract publication installed. The Root no longer
    holds the served price, so nothing is served until a newer price is published.
    """'''
        new='''    """A real M1 series pass keeps an unchanged raw price and its stream lineage.

    The peer changes the closed decision bar while retaining the raw price's event E.
    No newer raw scalar is accepted. The pass carries the Store scalar without its
    connection metadata; _kept_contract_price preserves the installed scalar's actual
    serving connection when all scalar types, values and Decimal text stay equal.
    The existing receipt and event time stay unchanged; no freshness is renewed.
    """'''
        text=replace_once(text,old,new)
        text=replace_once(text,'''    assert installed is held[0]
    assert installed.connection is None
    assert witness[0] is not installed
    assert witness[0].connection is not None
    assert prices.latest(BTC) is None
''','''    assert (
        installed.key,
        installed.price.as_tuple(),
        installed.event_ms,
        installed.received_mono_ns,
        installed.received_utc_ns,
        installed.open_time_ms,
        installed.closed,
    ) == (
        held[0].key,
        held[0].price.as_tuple(),
        held[0].event_ms,
        held[0].received_mono_ns,
        held[0].received_utc_ns,
        held[0].open_time_ms,
        held[0].closed,
    )
    assert installed.connection is not None
    assert installed.generation is not None
    assert installed.frame_sequence is not None
    assert (installed.connection, installed.generation, installed.frame_sequence) == (
        witness[0].connection,
        witness[0].generation,
        witness[0].frame_sequence,
    )
    served = prices.latest(BTC)
    assert served is not None
    assert (served.key, served.price.as_tuple(), served.event_ms, served.received_mono_ns) == (
        closed.key,
        closed.price.as_tuple(),
        closed.event_ms,
        closed.received_mono_ns,
    )
''')
        record['scopes']=[old_name,new_name,'test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage']
        record['rename']={old_name:new_name}
    else:
        text=replace_once(text,'from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog','from trader.store.audit_db import AuditContext, AuditHead, AuditIntegrityError, AuditLog')
        text=replace_once(text,'from trader.store.migrate import paper_database_settings','from trader.store.grade import SqliteGradeRecord\nfrom trader.store.migrate import paper_database_settings')
        marker='''def test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history(
'''
        assert marker in text
        # This insertion belongs after the prior helper and BEFORE the existing
        # parameter decorators, so the unchanged parameterization stays on its test.
        decorator='''@pytest.mark.parametrize(
    "restore_mode",
    ["none", "intervening_commit"],
)
'''
        assert text.count(decorator)==1
        helper='''async def _census_after_required_startup_grade(inputs: InitialInputs, previous: object) -> object:
    """Verify the actual reopened Writer's required audit before any readonly replay."""
    assert type(previous) is tuple
    assert len(previous) == 4
    old_head = previous[0]
    assert type(old_head) is AuditHead
    assert old_head.database_name == "paper.db"
    owner = inputs[3]._paper
    assert owner is not None

    def capture(writer: WriterConnection) -> object:
        head = AuditLog(writer, owner.clock).verify()
        assert writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (old_head.sequence,)) == [
            (old_head.row_hash,)
        ]
        tail = writer.query(
            "SELECT seq,database_name,book,actor,component,action,user,ai_provider,ai_model,"
            "input_ref,decision,risk_result,execution_result,prev_hash,row_hash,payload_json,"
            "ts_utc_ns,ts_ns,risk_record_hash FROM audit_log WHERE seq>? ORDER BY seq",
            (old_head.sequence,),
        )
        assert len(tail) == 1
        (
            sequence, database, book, actor, component, action, user, provider, model,
            input_ref, decision, risk, execution, previous_hash, row_hash, payload,
            utc_ns, legacy_ns, risk_record_hash,
        ) = tail[0]
        assert (database, book, actor, component, action) == (
            "paper.db", "PAPER", "SYSTEM", "execution.store.startup", "SQLITE_STARTUP_GRADE"
        )
        assert (user, provider, model, input_ref, decision, risk, execution, risk_record_hash) == (
            None, None, None, None, None, None, None, None
        )
        assert previous_hash == old_head.row_hash
        assert row_hash == head.row_hash
        assert sequence == head.sequence
        assert type(payload) is str
        grade = SqliteGradeRecord.model_validate_json(payload, strict=True)
        assert loads_strict(payload.encode("ascii")) == grade.to_audit_payload()
        assert type(utc_ns) is int
        assert utc_ns == legacy_ns
        physical = (
            head,
            tuple(writer.query("SELECT seq,kind,event_id,audit_seq FROM event_outbox ORDER BY seq")),
            tuple(writer.query("SELECT * FROM paper_order")),
            tuple(writer.query("SELECT * FROM paper_fill")),
        )
        assert physical[1:] == previous[1:]
        return physical

    return await owner.run(capture)


'''
        text=replace_once(text,decorator,helper+decorator)
        old='''    saved, financial, root, machine, physical = asyncio.run(commit_setting())
    with _same_actual_sqlite_store(initial_inputs) as restored_inputs:

        async def restore() -> None:
'''
        new='''    saved, financial, root, machine, physical = asyncio.run(commit_setting())
    with _same_actual_sqlite_store(initial_inputs) as restored_inputs:
        # Actual open_paper has written its required startup grade. Capture before
        # loading/replaying retained history, then require ENTIRE census equality.
        physical = asyncio.run(_census_after_required_startup_grade(restored_inputs, physical))

        async def restore() -> None:
'''
        text=replace_once(text,old,new)
        record['scopes']=['imports','_census_after_required_startup_grade','test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history']
        record['decision']='D-P5-READONLY-CENSUS-AFTER-STARTUP-GRADE-20261125'
    ast.parse(text,filename=relative)
    for prefix,data in (('before',before),('candidate',text.encode())):
        target=OUT/prefix/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
    record['candidate_before_format_sha256']=hashlib.sha256(text.encode()).hexdigest()
    changes[relative]=record
(OUT/'AUTHORING.json').write_text(json.dumps({'base':BASE,'paths':paths,'changes':changes,'scope':'CACHE_TEST_ONLY_NO_RUNTIME_OR_PRODUCT_EDITS'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'paths':len(paths),'base':BASE,'output':str(OUT)}))
