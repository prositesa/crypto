from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-observed-selector-budget-v1'
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=W).decode().strip()=='7aa85ff6e4dd88c9a673882b1ee4b14e73c4c9c4'
paths=['src/trader/store/repos/paper.py','tests/unit/store/test_paper_primary_effect_index.py','AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
raw={name:(W/name).read_bytes() for name in paths}
for name, value in raw.items():
    with (E/(name.replace('/','__')+'.BEFORE')).open('xb') as f: f.write(value)
texts={name:value.decode('utf-8').replace('\r\n','\n') for name,value in raw.items()}
old='''        matches = tuple(
            index
            for index, revision in enumerate(chain.revisions)
            if revision.event_id == origin["transition_event_id"]
        )'''
new='''        matches: list[int] = []
        for index, revision in enumerate(chain.revisions):
            writer.check_read_budget()
            if revision.event_id == origin["transition_event_id"]:
                matches.append(index)'''
assert texts[paths[0]].count(old)==1
texts[paths[0]]=texts[paths[0]].replace(old,new,1)
assert texts[paths[0]].replace(new,old,1)==raw[paths[0]].decode('utf-8').replace('\r\n','\n')
test=texts[paths[1]]
anchor='from tests.unit.service import test_native_paper_primary_effect_receiver as receiver_cases\n'
assert test.count(anchor)==1
test=test.replace(anchor,anchor+'from tests.unit.service import test_native_paper_primary_observed as observed_cases\n',1)
test=test.replace('from trader_domain.canonical_json import canonical_bytes\n','from trader_domain.canonical_json import canonical_bytes, loads_strict\n',1)
test+='''

@pytest.mark.parametrize("target", ["first", "middle", "last", "absent"])
def test_observed_ancestry_budget_scans_past_earlier_candidate_and_retries(
    original_paper: PaperRepository, target: str
) -> None:
    """Audited PUBLIC history plus MODEL selector DATA; no native reception/READY grant.

    Removing the per-revision check cannot stop at the second revision. Returning
    the first match early also misses that cut in the first-target case.
    """
    paper = original_paper
    cut = decode_financial(native_source().cut_json.encode("ascii"))
    state = cut.states[0]
    _root, machine, record, order = observed_cases._model_sent_prefix()
    assert record.scope == state.scope
    _evidence, origin_text = observed_cases._model_received_scalar(
        machine, record, order, order.quantity, order.quantity, 0
    )
    origin = loads_strict(origin_text.encode("ascii"))
    assert isinstance(origin, dict)
    genesis = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-SELECTOR-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=cut.inputs.utc_ns,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )

    def exercise(writer: WriterConnection) -> None:
        for revision in range(3):
            transition = (
                genesis
                if revision == 0
                else PaperTransition.model_validate(
                    {
                        **{name: getattr(genesis, name) for name in PaperTransition.model_fields},
                        "operation": "MARKET",
                        "operation_id": f"PUBLIC-SELECTOR-{revision}",
                        "expected_revision": revision,
                        "utc_ns": genesis.utc_ns + revision,
                    },
                    strict=True,
                )
            )
            with writer.transaction():
                paper._commit_pending(writer, transition)
        paper._sync(writer, (state.scope,))
        chain = next(iter(paper._chains.values()))
        assert len(chain.revisions) == 3
        index = {"first": 0, "middle": 1, "last": 2}.get(target)
        selected = None if index is None else paper._saved_at(writer, chain, index)
        event_id = "0" * 64 if selected is None else selected.event_id
        payload = {"plan_origin_json": canonical_bytes(origin | {"transition_event_id": event_id}).decode("ascii")}
        before = read_events(writer, after=0, limit=MAX_EVENT_BATCH)
        error = _BudgetCutError("second ancestry revision")
        fired = False

        def budget() -> None:
            nonlocal fired
            frame = _frame(PaperRepository._primary_observed_saved.__code__)
            if frame is not None and frame.f_locals.get("index") == 1:
                fired = True
                raise error

        with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
            paper._primary_observed_saved(writer, payload)
        assert fired
        assert caught.value is error
        if selected is None:
            with pytest.raises(AuditIntegrityError, match="PAPER_PRIMARY_OBSERVED_TRANSITION_ANCESTRY_REQUIRED"):
                paper._primary_observed_saved(writer, payload)
        else:
            assert paper._primary_observed_saved(writer, payload) == selected
        assert read_events(writer, after=0, limit=MAX_EVENT_BATCH) == before
        assert len(chain.revisions) == 3

    paper.owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
'''
# Keep all pre-existing test bodies intact; only append controls and two imports.
original_ast=ast.parse(raw[paths[1]].decode('utf-8'))
changed_ast=ast.parse(test)
old_functions={n.name:ast.dump(n,include_attributes=False) for n in original_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_functions={n.name:ast.dump(n,include_attributes=False) for n in changed_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
assert all(new_functions.get(k)==v for k,v in old_functions.items())
texts[paths[1]]=test
rule='2026-11-13 R6 ancestry selection: A replay selector over an in-memory revision history must check the original Writer read budget on every revision, including after an earlier match. Preserve the complete scan and exact-one-match refusal; a first-match shortcut is not equivalent. Causal cancellation controls must cover early, middle, last and absent targets using actual audited PUBLIC history and the original Writer, without upgrading MODEL selector data into native reception authority.'
for name in paths[2:4]: texts[name]+='\n\n'+rule+'\n'
anchor='## Now (current entries only)\n'
note='SOURCE WIP: R6 ancestry selector now performs the same complete exact-one-match scan with original Writer checkpoints; four PUBLIC-history/MODEL-selector controls added. Existing test functions AST-identical and production exact inverse held. Static/defaultPG/runtime UNRUN; no full S4/native/phase acceptance.'
assert texts[paths[4]].count(anchor)==1
texts[paths[4]]=texts[paths[4]].replace(anchor,anchor+'\n'+note+'\n',1)
for name in paths:
    assert (W/name).read_bytes()==raw[name]
    (W/name).write_bytes(texts[name].encode('utf-8'))
(E/'SOURCE_WIP.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'product_exact_inverse':True,'existing_test_AST_identical':True,'files':{n:{'before_sha256':hashlib.sha256(raw[n]).hexdigest(),'after_sha256':hashlib.sha256((W/n).read_bytes()).hexdigest()} for n in paths},'scope':'SOURCE_ONLY_UNRUN'},indent=2)+'\n',encoding='utf-8')
print('SOURCE_WIP exact inverse and existing test AST preserved',flush=True)
