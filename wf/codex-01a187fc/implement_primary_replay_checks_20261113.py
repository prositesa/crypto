from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-replay-read-checkpoints-v1'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(root,*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env,check=True,capture_output=True).stdout
assert git(W,'rev-parse','HEAD').decode().strip()=='4241525fc3c01980c167c0bd89a5bb6b6b9f02af'
assert not git(W,'diff','--name-only','--','.',':(exclude)deploy/router/bootstrap.toml')
assert not E.exists()
stamp=datetime.now(timezone.utc).isoformat()
claim=f'ANSWER {stamp} TO ROOT: SoleRoot claims R6 S4 original replay CPU checkpoints on PRIMARY4241525/04ac: _consume per-event without assuming a bound Risk journal; _rebuild entry/latest shortcut, backward checkpoint search and per-Saved iteration. Original design89877738 section7 and decisions5e4ca reused; no mirror verifier duplication, census nesting or constructor deadline. Causal controls use actual original Writer/SystemClock and explicit public DATA transitions, not native financial/READY acceptance. Remaining S4 selector/census/cost and R6 stages OPEN. AnyIO actual identity complete; one user READ-ONLY current trader-test image-id requested, no package/deploy release pending that answer.\n'
def now(root,note):
    p=root/'docs/HANDOFF.md';raw=p.read_bytes();s=raw.decode('utf-8').replace('\r\n','\n');a='## Now (current entries only)\n';assert s.count(a)==1
    s=s.replace(a,a+'\n'+note,1)
    s=s.replace('لا يوجد قرار رأس مال أو أمر راوتر مطلوب من المستخدم الآن','لا يوجد قرار رأس مال مطلوب؛ المطلوب الحالي قراءة image-id لحاوية الاختبار فقط')
    assert p.read_bytes()==raw;p.write_bytes(s.encode('utf-8'))
now(R,claim);assert not git(R,'diff','--cached','--name-only');git(R,'diff','--check','--','docs/HANDOFF.md');git(R,'add','--','docs/HANDOFF.md');git(R,'commit','-m','Claim remaining replay budget gaps and record current image read');git(R,'push','origin','main')
E.mkdir()
paths=['src/trader/store/repos/paper.py','tests/unit/store/test_paper_primary_effect_index.py']
original={n:(W/n).read_bytes() for n in paths}
for n,raw in original.items():(E/(n.replace('/','__')+'.before')).write_bytes(raw)
p=W/paths[0];s=original[paths[0]].decode('utf-8')
subs={
    '                for event in events:\n                    with (':'                for event in events:\n                    writer.check_read_budget()\n                    with (',
    '        """Revisions [start, stop) from the nearest checkpoint, each digest re-proven."""\n        if start ==':'        """Revisions [start, stop) from the nearest checkpoint, each digest re-proven."""\n        writer.check_read_budget()\n        if start ==',
    '        while not chain.revisions[first].checkpoint:\n            first -= 1':'        while not chain.revisions[first].checkpoint:\n            writer.check_read_budget()\n            first -= 1',
    '        for index in range(first, stop):\n            revision = chain.revisions[index]':'        for index in range(first, stop):\n            writer.check_read_budget()\n            revision = chain.revisions[index]',
}
for a,b in subs.items():assert s.count(a)==1;s=s.replace(a,b,1)
inverse=s
for a,b in reversed(tuple(subs.items())):inverse=inverse.replace(b,a,1)
assert inverse.encode('utf-8')==original[paths[0]]
p.write_bytes(s.encode('utf-8'))
p=W/paths[1];s=original[paths[1]].decode('utf-8')
s=s.replace('from tests.unit.service import test_native_paper_market_refresh as market_cases\n','from tests.unit.risk.test_paper_native_inputs import native_source\nfrom tests.unit.service import test_native_paper_market_refresh as market_cases\n',1)
s=s.replace('from trader_domain.clock import SystemClock\n','from trader_domain.clock import SystemClock\nfrom trader_domain.paper_financial import decode_financial\nfrom trader_domain.paper_ports import PaperTransition\n',1)
s+='''

def test_unbound_replay_budget_stops_before_the_next_original_event(
    tmp_path: Path,
) -> None:
    """No bound journal may be assumed for cancellation of original outbox DATA."""
    owner = WriterThread(
        paper_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        SystemClock(),
    )
    try:
        paper = PaperRepository(owner)

        def exercise(writer: WriterConnection) -> None:
            for _ in range(3):
                _marker(paper, writer)
            events = read_events(writer, after=0, limit=MAX_EVENT_BATCH)
            assert len(events) == 3 and paper._risk is None
            error = _BudgetCutError("second original event")
            fired = False

            def budget() -> None:
                nonlocal fired
                frame = _frame(PaperRepository._consume.__code__)
                if frame is not None and frame.f_locals.get("event") == events[1]:
                    fired = True
                    raise error

            with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
                paper._sync(writer, ())
            assert fired and caught.value is error
            assert paper._after == events[0].sequence
            assert paper._trust is None
            paper._sync(writer, ())
            assert paper._after == events[-1].sequence
            assert read_events(writer, after=0, limit=MAX_EVENT_BATCH) == events

        owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        owner.close()


@pytest.mark.parametrize("point", ["latest", "search", "terminal"])
def test_rebuild_budget_covers_original_ram_only_paths(
    original_paper: PaperRepository, point: str
) -> None:
    """Actual audited PUBLIC DATA chain, not a native economic permission/READY proof."""
    paper = original_paper
    cut = decode_financial(native_source().cut_json.encode("ascii"))
    state = cut.states[0]
    genesis = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-BUDGET-GENESIS",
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
        for revision in range(12):
            transition = genesis if revision == 0 else PaperTransition.model_validate(
                {
                    **genesis.model_dump(),
                    "operation": "MARKET",
                    "operation_id": f"PUBLIC-BUDGET-{revision}",
                    "expected_revision": revision,
                    "utc_ns": genesis.utc_ns + revision,
                },
                strict=True,
            )
            with writer.transaction():
                paper._commit_pending(writer, transition)
        paper._sync(writer, (state.scope,))
        assert len(paper._chains) == 1
        chain = next(iter(paper._chains.values()))
        count = len(chain.revisions)
        assert count == 12
        start = {"latest": count - 1, "terminal": 0}.get(point)
        if start is None:
            start = next(
                i for i, row in enumerate(chain.revisions[:-1]) if not row.checkpoint
            )
        stop = start + 1 if point == "search" else count
        expected = paper._rebuild(writer, chain, start, stop)
        error = _BudgetCutError(point)
        fired = False

        def budget() -> None:
            nonlocal fired
            frame = _frame(PaperRepository._rebuild.__code__)
            if frame is None:
                return
            values = frame.f_locals
            reached = (
                (point == "latest" and "first" not in values)
                or (point == "search" and "first" in values and "audit" not in values)
                or (point == "terminal" and values.get("index") == count - 1)
            )
            if reached:
                fired = True
                raise error

        with pytest.raises(_BudgetCutError) as caught, writer.read_budget(budget):
            paper._rebuild(writer, chain, start, stop)
        assert fired and caught.value is error
        assert paper._rebuild(writer, chain, start, stop) == expected
        assert len(chain.revisions) == count

    paper.owner.call(exercise, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
'''
compile(s,str(p),'exec');p.write_bytes(s.encode('utf-8'))
lesson='Original Python replay paths that can return or advance entirely in RAM need their own Writer.check_read_budget checkpoint: a bound Risk journal or a later SQL query is not guaranteed. Check before the next event, the latest-Saved shortcut, backward checkpoint search and final-Saved append. Causal tests must remove each checkpoint to expose overrun while retaining actual audited DATA and Writer ownership; constructor/no-budget behavior stays unchanged.'
for n in ('AGENTS.md','docs/spec/mistakes-ledger.md'):
    p=W/n;raw=p.read_bytes();assert lesson not in raw.decode('utf-8');p.write_bytes(raw+('\n\n2026-11-13 R6 RAM replay checkpoints: '+lesson+'\n').encode('utf-8'))
now(W,claim+'SOURCE WIP: four original checkpoints plus four causal controls, not yet static/runtime qualified.\n')
report={'status':'SOURCE_WIP_UNQUALIFIED','base':'4241525fc3c01980c167c0bd89a5bb6b6b9f02af','source_inverse_exact':True,'changes':{n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in paths},'remaining':['Static and four causal runtime controls','S4 other selectors/census and production-size costs','R6 complete integration and phase acceptance']}
(E/'SOURCE_WIP.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report),flush=True)
