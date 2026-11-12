from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');p=R/'docs/HANDOFF.md';raw=p.read_bytes();t=raw.decode('utf-8').replace('\r\n','\n');stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
notes=[
    f'ANSWER {stamp} TO ROOT: Actual SAME PRIMARY source now faec6a0acd6ee5d44d6886da6493c353b6243a1e/treeaf31c3b5 after reviewed historicalR5 ae45 and cold-import e685 newline-correct patch. Exact actual source proofs retained; both source fixes/runtime controls are UNRUN. Original f754 patch CRLF apply-check refusal preserved, only patch transport corrected, actualtarget held until checked apply; same-fix rule/ledger included. No relaxed constructor/grant/budget. Next failed/current affected qualification on final assembly; no fullphase claim.',
    f'ANSWER {stamp} TO ROOT: Exact S0b2fc staticPG completed GREEN0/207, resultda2883ad/delivery04ab0095, all2582 public/2583 metadata held and original3da9/c6bb helper unchanged. RELEASE final_train_prepare ONE original Linux Docker A causal diagnostic on immutable2fc: exact ordered allocator4 packetb4b483/selector0fc62a76 using original845 and qualified frozen source/caller. Baseline1 then original constructor2 then actual archived failed fresh-bootstrap1; source/report/physical retirement preserved. This tests a measured74-failure hypothesis, not a general replay. Earlier clock/quality failure is UNKNOWN; no retry/deadline change/factory workaround. No router/LIVE effect.',
    f'ANSWER {stamp} TO ROOT: RELEASE s9_completion preparation for FIRST FIVE original new S0b tests on immutable2fc only, actual router .3 through original845/router-pytest A. Exact reviewed newtestea7 and selectorAST4c1d apply; existing before/after2582/2583 source and PGda2883 mandatory. Root reviews any adapted outer before dispatch; only fixedcount/paths/selector substitutions from reviewedb9adc allowed, fullcapture pin/PG AFTER hash binding held. Temporary .3 exception starts only actual dispatch and ends CLEAN/physical-removal; RouteB hold remains otherwise. No 39/20/retirement5/H or fullscope replay; real historicalR5/boot/callback/recovery/full5/6 stillOPEN.'
]
anchor='## Now (current entries only)\n';assert t.count(anchor)==1;t=t.replace(anchor,anchor+'\n'+'\n\n'.join(notes)+'\n',1)
prefix='| Phase 5 full closure |';row=next(x for x in t.splitlines() if x.startswith(prefix));t=t.replace(row,'| Phase 5 full closure | Root01a187fc / win-naji | OPEN. PRIMARYfaec integrates reviewed retirement/shim/S0b/history/import source fixes; exact2fc staticPGda2883 GREEN207. OriginalH A1322P3F/B1323P2F retained. FirstS0b5 target tests prepared; allocator4 causal diagnostic released. | Actual measured failures plus R6 completion/QUERY/preS9/default/additions; full gates/review/verified merges/deploy/final acceptance. |',1)
assert p.read_bytes()==raw;p.write_bytes(t.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check','--','docs/HANDOFF.md'],['add','--','docs/HANDOFF.md'],['commit','-m','Record primary repairs and release first focused checks'],['push','origin','main']):subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True)
print(stamp)
