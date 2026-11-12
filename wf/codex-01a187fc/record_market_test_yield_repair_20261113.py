from __future__ import annotations
import ast
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-protection'
E=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/r6-receive-market-lifetime-4744/root-repair-v1/coherent-4744-v1/test-yield-repair-v1'
assert E.is_relative_to(R/'.cache') and '..' not in E.parts
E=Path('\\\\?\\'+str(E)); E.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args: str)->bytes:
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env,check=True,capture_output=True).stdout
def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()=='7d544be380335dcde930b99e447e2a775044a591'
assert not git('diff','--cached','--name-only')
name='tests/unit/service/test_native_protection_market_retirement.py'
old=git('show','HEAD:'+name); new=(W/name).read_bytes()
assert sha(old)=='89686b5dc0a13791ae1444a63ea422499330b3b1ba705ca544fd17cdf7d89c98'
old_text=old.decode('utf-8').replace('\r\n','\n'); new_text=new.decode('utf-8').replace('\r\n','\n')
assert new_text.count('await asyncio.sleep(0.001)')==2
assert new_text.replace('await asyncio.sleep(0.001)','await asyncio.sleep(0)')==old_text
tree=ast.parse(new_text)
parents={child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
for call in ast.walk(tree):
    if not isinstance(call,ast.Call) or ast.unparse(call.func)!='asyncio.sleep' or not call.args or not isinstance(call.args[0],ast.Constant) or call.args[0].value!=0:
        continue
    p=parents.get(call)
    while p is not None and not isinstance(p,(ast.FunctionDef,ast.AsyncFunctionDef)):
        assert not isinstance(p,(ast.For,ast.While,ast.AsyncFor)), 'lesson5 literal failure remains'
        p=parents.get(p)
service=W/'src/trader/sys/service/paper_protection.py'
assert sha(service.read_bytes())=='94dd223ddcb3eff60bac1f671cb3f8be23461331eab1b34ccc84b03243c42742'
(E/'test.before-literal-yield.py.txt').write_bytes(old)
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
paths=[W/'docs/HANDOFF.md',W/'AGENTS.md',W/'docs/spec/mistakes-ledger.md']
raws={p:p.read_bytes() for p in paths}; texts={p:b.decode('utf-8').replace('\r\n','\n') for p,b in raws.items()}
hf,agents,ledger=paths
note=(f'ANSWER {stamp} TO ROOT/CLAUDE: Current coherent7d544 PG is terminal RED8ea26ad9, source2581/2582 held. '
      'Its ONLY emitted failure is lesson5: two asyncio.sleep(0) literals inside the new fixed3 cancellation loop (lines29/31); no ARM test ran and this does not prove observed starvation. '
      'Root corrected only those literals to0.001 seconds, preserving all assertions/cancellation counts/other methods and exact product94dd. '
      'Original test8968 and failed receipt retained in test-yield-repair-v1; exact inverse and changed-test Ruff/format PASS; native5 UNRUN and current successor PG required. '
      'Root also found inherited missing helper pin in dedicated native caller05dd before dispatch. Repaired outerb9adc2a9 pins wholef344 before AST/exec and after, and binds saved AFTER bytes to actual PG after_sha256. '
      'Original05dd/prep17db preserved, original845/tools/source/oldruntime evidence unchanged. NEXT current static qualification on this narrow successor, then FIRST five native cases under explicit Root release. No whole integration or phase acceptance.')
t=texts[hf]; anchor='## Now (current entries only)\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| Native PAPER protection producer |'; rows=[s for s in t.splitlines() if s.startswith(prefix)]; assert len(rows)==1
t=t.replace(rows[0],'| Native PAPER protection producer | Root source/qualification + s9 cache history; SAME PR174 / win-naji | Product94dd reviewed; coherent7d544 PG RED8ea26ad9 on two new-test zero-delay loop literals only, source held. Narrow literal fix now static PASS; original8968/failure retained. Native5 UNRUN; historical/V2/genuine producer/runtime/phase OPEN. | Current successor PG then bounded native5; actual coordinated integration and full acceptance. |',1)
summary='## ملخص للمستخدم (Arabic summary for the user)\n\n'; assert summary in t
t=t.replace(summary,summary+'- التأهيل المتكامل رفض انتظارًا صفريًا في حلقة الاختبار الجديد؛ صُحّح السطران وحُفظ الرفض، والاختبارات الخمسة لم تُشغّل على الراوتر بعد. كود الحماية المراجع لم يتغير.\n\n',1)
a=texts[agents]; marker='## 5. Before you stop (or when a usage limit is near)'; assert a.count(marker)==1
rule='- Lifecycle tests obey the original nonzero-yield rule even for a fixed small cancellation loop. Before the first expensive pre-gate, inspect new loop waits with its literal/async-loop guards as well as Ruff; keep cancellation counts and assertions unchanged when fixing a refused zero-delay yield. A static refusal is not an observed target-hardware starvation result.'
assert rule not in a; a=a.replace(marker,rule+'\n\n'+marker,1)
l=texts[ledger]; sep='|---|---|---|---|---|---|---|'; assert sep in l
row='| 2026-11-12 | Codex/Root | New fixed3 cancellation test used asyncio.sleep(0) twice inside its loop despite lesson5 | Current coherent pre-gate8ea26ad9 RED; native five cases never launched | Ruff and the task-lifetime review were mistaken for coverage of the separate project loop guard | Change only the two waits to positive1ms; preserve assertions, product source and original refusal; apply actual loop guards before expensive qualification | root-repair-v1/coherent-4744-v1/test-yield-repair-v1; original test8968 and current PG8ea26ad9 |'
l=l.replace(sep,sep+'\n'+row,1)
for p,newtext in ((hf,t),(agents,a),(ledger,l)):
    assert p.read_bytes()==raws[p],str(p)
    p.write_bytes(newtext.encode('utf-8'))
proof={'utc':stamp,'parent':'7d544be380335dcde930b99e447e2a775044a591','test_old_sha256':sha(old),'test_new_sha256':sha(new),'exact_text_inverse':'ONLY_TWO_LOOP_WAIT_LITERALS_0_TO_0.001','literal_guard':'NO_ZERO_SLEEP_CALLS_INSIDE_LOOPS','service_sha256':sha(service.read_bytes()),'ruff_check_format':'PASS_CHANGED_TEST_ONLY','runtime':'UNRUN','previous_pg':'RED_8ea26ad9_SOURCE_HELD_NO_NATIVE','source_review':'cdb40ada_PRODUCT_UNCHANGED','caller_repair_review':'ROOT_THREE_BLOCK_INVERSE_READ_CLOSED0_SOURCE_ONLY_b9adc2a9'}
(E/'SOURCE_REPAIR_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'test_new_sha256':sha(new),'proof_sha256':sha((E/'SOURCE_REPAIR_PROOF.json').read_bytes()),'utc':stamp}))
