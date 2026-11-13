from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=R/'.cache/claude-85437152/p5-primary-receiver/r6-empty-engine-budget-v1'
assert subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=W).decode().strip()=='4492145986a9a2e0f0d5e1a2cb0de36b069c1cfa'
paths=['src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_fresh_bootstrap.py','AGENTS.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
raw={n:(W/n).read_bytes() for n in paths}
for n,b in raw.items():
    with (E/(n.replace('/','__')+'.BEFORE')).open('xb') as f:f.write(b)
texts={n:b.decode('utf-8').replace('\r\n','\n') for n,b in raw.items()}
old='''        for engine in saved.transition.state.engines:
            for order in engine.orders:
                body = dict(current.machine.dispatches).get(order.request.dispatch_key)'''
new='''        for engine in saved.transition.state.engines:
            writer.check_read_budget()
            for order in engine.orders:
                body = dict(current.machine.dispatches).get(order.request.dispatch_key)'''
assert texts[paths[0]].count(old)==1
texts[paths[0]]=texts[paths[0]].replace(old,new,1)
assert texts[paths[0]].replace(new,old,1)==raw[paths[0]].decode('utf-8').replace('\r\n','\n')
test=texts[paths[1]]
type_anchor='if TYPE_CHECKING:\n    from trader_domain.market_models import SymbolSnapshot\n'
assert test.count(type_anchor)==1
test=test.replace(type_anchor,'if TYPE_CHECKING:\n    from trader.store.connection import WriterConnection\n    from trader_domain.market_models import SymbolSnapshot\n',1)
helper='''class _ProjectionBudgetCutError(Exception):
    """Causal cut through the original Writer, never a replacement clock or owner."""


async def _assert_original_empty_engine_projection_budget(
    paper: PaperRepository, journal: PaperRiskRepository, saved: PaperSaved
) -> None:
    assert saved.transition.state.engines
    assert all(not row.orders for row in saved.transition.state.engines)

    def exercise(writer: "WriterConnection") -> None:
        publication = journal._publication
        assert publication is not None
        before = AuditLog(writer, paper.owner.clock).verify()
        journal.check_primary_core_projection(writer, saved)
        error = _ProjectionBudgetCutError("original empty engine")
        fired = False

        def budget() -> None:
            nonlocal fired
            frame = sys._getframe(1)
            while frame is not None:
                if frame.f_code is PaperRiskRepository.check_primary_core_projection.__code__:
                    if "engine" in frame.f_locals:
                        fired = True
                        raise error
                    return
                frame = frame.f_back

        with pytest.raises(_ProjectionBudgetCutError) as caught, writer.read_budget(budget):
            journal.check_primary_core_projection(writer, saved)
        assert fired
        assert caught.value is error
        journal.check_primary_core_projection(writer, saved)
        assert journal._publication is publication
        assert AuditLog(writer, paper.owner.clock).verify() == before

    await paper.owner.run(exercise)


'''
anchor='def test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool('
assert test.count(anchor)==1;test=test.replace(anchor,helper+anchor,1)
join='''                            assert str(journal._effect_index_state) == "COMPLETE"
                            cut = history.financial'''
replacement='''                            assert str(journal._effect_index_state) == "COMPLETE"
                            await _assert_original_empty_engine_projection_budget(paper, journal, saved)
                            cut = history.financial'''
assert test.count(join)==1;test=test.replace(join,replacement,1)
texts[paths[1]]=test
rule='2026-11-13 empty-engine projection reads: A per-order SQL budget does not cover engines with zero orders. Check the original Writer read budget at each engine before entering its order loop. Prove the cut and unchanged retry using the genuine GR1 publication/Saved and original Writer; do not donate a model publication merely to reach the branch. Other order loops and production-size costs retain their own acceptance debt.'
for n in paths[2:4]:texts[n]+='\n\n'+rule+'\n'
anchor='## Now (current entries only)\n';assert texts[paths[4]].count(anchor)==1
texts[paths[4]]=texts[paths[4]].replace(anchor,anchor+'\nSOURCE WIP: original Core projection per-engine Writer checkpoint applied; genuine GR1/real Writer budget control added without replacing original producers, clock or assertions. Exact product inverse held; statics/defaultPG/changed control UNRUN. No whole S4/R6/phase acceptance.\n',1)
for n in paths:
    assert (W/n).read_bytes()==raw[n];(W/n).write_bytes(texts[n].encode('utf-8'))
(E/'SOURCE_WIP.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'product_exact_one_checkpoint_inverse':True,'source_before_sha256':hashlib.sha256(raw[paths[0]]).hexdigest(),'files':{n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in paths},'scope':'SOURCE_ONLY_UNRUN'},indent=2)+'\n',encoding='utf-8')
print('SOURCE WIP: one original checkpoint and genuine changed control',flush=True)
