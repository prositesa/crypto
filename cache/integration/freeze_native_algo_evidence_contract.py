from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
assert hashlib.sha256((R / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest() == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
paths = ['src/trader_domain/recon_model.py','src/trader_domain/exec_machine.py','tests/unit/recon/test_compare.py']
evidence = {'disposition':'APPROVED_PRECISE_DATA_SIDECAR_SOURCE_NOT_ACCEPTANCE','owner':'P6 same native-reconciliation-runtime task; Root integrated review','effective_scope':'P5 a370c679 E3/E13/E17, AM5 private READ/SQL only; no Core CEX-write grant','source_pins':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'allowed_nodes':['recon_model._Comparison.__init__','recon_model._compare_algo','recon_model.compare','WHOLE tests/unit/recon/test_compare.py'],'api':'compare(..., *, algo_evidence: list[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]] | None = None)','constraints':['Exact initially EMPTY built-in list only, or None; legacy no-sink behavior and original selector/verdict/wire/order unchanged.','Retain SAME originally constructed selected AlgoEvidence, call original apply_algo_evidence exactly once, append same original before/after/evidence/effects in original algo_updates order.','No copied selector/effect math, fabricated STREAM, public DTO authority, schema/CEX-write permission or SQL-only full-consumer claim.','Full original FINISHED/START_CHILD/unknown effects must reach genuine ProtectionDesk/Cover/native publication consumer under actual Source pass/Store/Clock/account/Guard custody.','Static current-anchor/input qualification and meaningful changed/refusal/sidecar controls before native. Existing1325 pre-move baseline retained; native new scopes UNRUN quiet TRAIN6F.'],'full_scope':'Actual complete Source/ALGO/absence/SYSTEM/quarantine/PAPER/native/gates/merge/phase remainOPEN'}
out = Q / 'ROOT_ALGO_EVIDENCE_SIDECAR_CONTRACT.json'
assert not out.exists()
out.write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=R)==b''
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines=old.decode('utf-8').splitlines()
idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
lines.insert(idx+2,'ANSWER 2026-11-07 14:32 UTC TO P6/CLAUDE: Root APPROVES precise optional ALGO DATA sidecar after actual _compare_algo/source trace: algo_evidence list[(same AlgoRecord before,after,original AlgoEvidence,original tuple[AlgoEffect,...])]|None, exact initially empty built-in list only. Same original apply_algo_evidence ONCE, same algo_updates order/selector/no-sink/verdict/wire behavior. Lease only _Comparison.__init__/_compare_algo/compare +whole test_compare, preserving current order-evidence remedy. Contract ROOT_ALGO_EVIDENCE_SIDECAR_CONTRACT.json pins actual source; full FINISHED/START_CHILD/unknown consumer through actual ProtectionDesk/Cover/Source publication remains REQUIRED, no SQL-only completion/CEX grant. Native quietF0 unchanged. UID handed Root precise new2file PAPER clock supplier; wrappers approved to delegate original algorithms with genuine lifetime checks, frozen owner packet pending before source.')
assert p.read_bytes()==old
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: bind original algo evidence sidecar scope'],['git','push','origin','main']]:
    subprocess.run(args,cwd=R,check=True)
print(out)
