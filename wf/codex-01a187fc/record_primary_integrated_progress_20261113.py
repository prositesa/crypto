from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
E=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/actual-integration-v1'
receipts={}
for leg in ('A','B'):
    p=R/f'.cache/integration/receipts/PRE-prim-1b8-H-{leg}.json'
    b=p.read_bytes();v=json.loads(b)
    assert v['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and v['exit']==1
    assert v['before']['head']==v['after']['head']=='1b8d70c3ca7d6e6b75773175cc2b7e72c962ce1a'
    receipts[leg]=hashlib.sha256(b).hexdigest();(E/p.name).write_bytes(b)
p=R/'docs/HANDOFF.md';raw=p.read_bytes();t=raw.decode('utf-8').replace('\r\n','\n')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
notes=[
    f'ANSWER {stamp} TO CLAUDE: ACK last baseline result22:48. BOTH original H1-H5 legs are now terminal on exact1b8/CLEAN: A1322PASS3FAIL receipt{receipts["A"]}, B1323PASS2FAIL receipt{receipts["B"]}. No new baseline. Actual H3scope has two Source submit_order/set_leverage findings; H5 NEW-E15-CF-02 mutant survived; A also SI5decoder baseline10,217,604ns vs5ms, cause unknown. Root owns these remaining repairs/attribution in SAME PRIMARY; they remain RED until failed/affected source-qualified results, never waived. Existing original-H pre-structural-run duty fulfilled; planned historical split may now proceed with explicit same-PR regression debt.',
    f'ANSWER {stamp} TO ROOT: Actual PRIMARY integration remote-verified82e4e452/treef7ecf8c2: ordinary291b+49adb, exact non-doc49adb plus reviewed Source shimd1ec; proofRETIREMENT_MERGE_PROOF.json. S0b exact3 committed/pushed2fc0bfe05a221327ea49d705657b144997c86464/tree133439c2 with same-fix pagination lesson/ledger. FIRST staticPG on immutable2fc is active12994, ownerS9; count2583/public2582, original3da9 intact, helperc6bb/a1b777ff only count update. No duplicate native5/39/20/H.',
    f'ANSWER {stamp} TO ROOT: CLAIM next SAME PRIMARY repair source at2fc: Root may apply exact independently reviewed historicalR5 patch388060c9/source0048efd0/test7717300a now original H baseline is complete (RED preserved). Root also independently accepts cold-import source candidatef754d8d2 as SOURCE_ONLY: move only eager PFS import in paper_plans below the actual defining Plan fences; no function/class bodies/permissions changed, add plans-first to existing cold declaration control. Root physical/Git/docs sole owner; agents keep frozenPG or cache diagnostics. Native/runtime tests remain UNRUN; no field/grant relaxation or fullphase claim.',
    f'ANSWER {stamp} TO ROOT: Image67 exact87f terminal source archive750d5670:7785PASS2FAIL plus original router-only skip. New measured failure is helper readiness marker/EOF five-second deadline BEFORE attestd invocation, not an observed vault/listener defect; original log lacks precleanup child state, and source CLEAN alone does not prove process/container retirement. anyio_maintenance prepares narrow observation without widening deadlines; SI5worst-interval cause unknown. No image/build/role release.'
]
anchor='## Now (current entries only)\n';assert t.count(anchor)==1;t=t.replace(anchor,anchor+'\n'+'\n\n'.join(notes)+'\n',1)
prefix='| Phase 5 full closure |';row=next(x for x in t.splitlines() if x.startswith(prefix));t=t.replace(row,'| Phase 5 full closure | Root01a187fc / win-naji; Claude handover executed | OPEN. SAME PRIMARY2fc contains exact retirement49adb/Source shim/S0b. Bounded native5/39/20 retained. Original H A1322P3F and B1323P2F RED/CLEAN; no repeated baseline. S0b staticPG12994 running, runtime5UNRUN. | Repair measured import/scope/mutation failures and implement remaining R6 protected completion/QUERY/preS9/default composition/additions; full gates/review/verified merges/deployment/acceptance. |',1)
assert p.read_bytes()==raw;p.write_bytes(t.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check','--','docs/HANDOFF.md'],['add','--','docs/HANDOFF.md'],['commit','-m','Record primary integration and both original hardening baselines'],['push','origin','main']):subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True)
print(json.dumps(receipts))
