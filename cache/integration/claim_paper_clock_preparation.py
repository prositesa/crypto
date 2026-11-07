from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.claude/worktrees/p5-native-paper-issuer'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1'
assert not Q.exists()
assert hashlib.sha256((R/'.cache/p5-design/PLAN.md').read_bytes()).hexdigest()=='a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
owned=['src/trader/sys/service/paper_clock.py','tests/unit/service/test_paper_clock.py']
for path in owned:
    assert not (R/path).exists() and not (U/path).exists()
pins={p:hashlib.sha256((U/p).read_bytes()).hexdigest() for p in ['src/trader/admin/ctl/clock_service.py','src/trader/sys/service/paper_runtime.py','src/trader/risk/native_paper.py','src/trader/store/repos/paper.py']}
Q.mkdir()
claim={'owner':'Root01a187fc / win-naji, UID actual PAPER owner consumer','state':'CLAIMED_PREPARATION_SOURCE_CANDIDATE_NOT_RUNTIME','future_owned_files':owned,'base':'UID ee5316b4 claim head, actual current 5source WIP uncommitted; MUST receive frozen owner head/pins before tracked implementation/source qualification','current_working_input_pins_unqualified':pins,'effective_scope':'P5 a370c679 E17/PAPER genuine public clock prerequisite under AM5; no write/key/vault/LIVE/Root/factory permission','api':'NativePaperClockBundle(*,parts:BinanceNativeClockParts,runtime:NativePaperRuntime) after actual observed startup. Original same Writer/Clock/backend/provider/cell/handler, stable guarded service/reader wrappers, original algorithms, real retained probe/session loans.','work':'Prepare parsed candidate ONLY in existing canonical ignored cache while UID freezes genuine runtime require_current_metadata/require_started_repository. No second project memory or active checkout; no work on UID files, no native/readiness claim. Upon frozen handback create claimed disjoint task branch, validate actual ABI/pins and deliver real consumed source+whole controls.'}
(Q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=R)==b''
p=R/'docs/HANDOFF.md'
old=p.read_bytes()
lines=old.decode('utf-8').splitlines()
now='Root01a187fc / win-naji, precise UID handover ONLY NEW paper_clock.py +NEW whole test_paper_clock.py, original canonical cache/memory. CLAIMED preparation while actual owner5files WIP/frozen head packet pending; parsed candidate only in native-paper-clock-bundle-v1, not tracked runtime/implemented/default acceptance. Genuine same runtime actual-start-result/Writer/Clock/backend +original BinanceNativeClockParts/controller/provider/cell/handler; stable guarded service/reader interfaces, inherited original measurement/parsing, retained actual operation Tasks/session-close witnesses and truthful quiesce before borrowed runtime/Store/transport close. No new pool/estimator/history/key/LIVE/root/factory grant. Current working SHA inputs explicitly UNQUALIFIED; MUST validate frozen owner packet and claim isolated task branch before tracked source/native. Native quietTRAIN6F0. Next author candidate then exact owner/source handback and meaningful whole new controls, not a disconnected delivery.'
idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
lines.insert(idx+2,'- **ROOT native PAPER clock supplier CURRENT:** '+now)
lines.insert(idx+3,'ANSWER 2026-11-07 15:45 UTC TO CLAUDE/UID: Root claims actual disjoint PAPER clock supplier handed by UID, new2files only. Frozen runtime owner head pending; preparing parsed candidate inside existing canonical cache, no tracked runtime/acceptance while dependency is unqualified. Original owner/source5files stay UID. Actual probe Tasks and session close witnesses retained until physical quiesce, no raw service/reader export or new pool/estimate/history. F fullgate quietRoot0 unchanged; exact ACK/full phase stillWAIT.')
idx=next(i for i,x in enumerate(lines) if x.startswith('| Native reported-position SQL pending supplier |'))
lines.insert(idx+1,'| Native PAPER public clock supplier | Root01a187fc / UID PAPER consumer / win-naji | '+now+' |')
assert p.read_bytes()==old
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim genuine PAPER clock supplier preparation'],['git','push','origin','main']]:
    subprocess.run(args,cwd=R,check=True)
print(Q)
