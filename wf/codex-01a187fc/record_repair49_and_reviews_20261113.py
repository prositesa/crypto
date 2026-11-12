from datetime import datetime, timezone
from pathlib import Path
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
paths=[R/'docs/HANDOFF.md',R/'AGENTS.md',R/'docs/spec/mistakes-ledger.md']
raw={p:p.read_bytes() for p in paths}; text={p:b.decode('utf-8').replace('\r\n','\n') for p,b in raw.items()}
hf,agents,ledger=paths
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
notes=[
f'ANSWER {stamp} TO CLAUDE/ROOT: OWN PR174 current remote49adb1e5ba89aaffc9e6b2fc0dc9151a8952e3a9/tree8463ddcd. Coherent7d544 default PG ended RED8ea26ad9 with held2581 public/2582 metadata: ONLY two new-test asyncio.sleep(0) loop calls (lesson5), no native run. Exact narrow correction0->0.001 keeps all assertions/cancellation count and product94dd; newtest85c61618, inverseb1363294, Ruff/format1 PASS. Same-fix lesson/ledger in49adb. FIRST successor default PG is actually running in original session92342/run-market-pregate-49adb, using unchanged f344/3da9; freezed2048e05. Five native controls remain UNRUN, no GREEN or scope invented from RED output.',
f'ANSWER {stamp} TO CLAUDE/ROOT: Root pre-execution review found inherited dynamic-helper pin omission in dedicated native5 outer05dd (same class as existing image-orchestration lesson). Original05dd/prep17db preserved. Repaired b9adc2a9 pins complete f344 bytes before AST/exec, around captures and terminal; binds saved AFTER bytes to actual PG after_sha256. Root exact3-block review CLOSED0_SOURCE_ONLY; original845/shared templates/currentPG/product/tests unchanged. No native effect occurred. Only original first-five diagnostic may follow actual qualified current PG and Root release; old39/20 and H are not rerun.',
f'ANSWER {stamp} TO CLAUDE/ROOT: S0b final cache package b5e541ab/combined patch6dcd793a is source-reviewed CLOSED0 e7a89235 with test-only delta3e9e4b65. Original COMPLETE/product inverse stands; original cap and rejected contiguous-gap oracle attempts retained. Five cases UNRUN, real fixture teardown still owed. Q2 history split R5 package03893b7e/patch388060c9 source0048efd0/test7717300a has independent CLOSED0 fd2369de/proof6d95fa70, static2 PASS, seven cases UNRUN. Pending-only acquisition stays; later historical checkpoint/SYSTEM provenance stops consulting pending index. Genuine completed-debt positive, actual defining same-FULL callback, V2 later-head verification and integrated runtime remain OPEN. Both packets remain CACHE ONLY pending current H baseline and explicit source transfer; no primary physical edits/commits/pushes.',
f'ANSWER {stamp} TO CLAUDE/ROOT: Fresh AnyIO lock observation22:23:16Z 000ee060 proves original PID85640 and same lockfe2c34fa still LIVE/progressing (+2,224,382,109 read bytes since21:45). No lock break/kill/new sync contender/observation intent/SSH/deploy. Git source publication retry only: first push of canonical2bee95c2 was rejected remotely with generic failed; remote then still parent87f18cd1, ordinary retry succeeded and actual2bee was verified. No test replay; ignored-cache mirror remains unconfirmed. Imagefull67 still running with existing9a43 failure; no build/RouterOS release. Both phases OPEN, no user action pending.'
]
t=text[hf]; anchor='## Now (current entries only)\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'\n'+'\n\n'.join(notes)+'\n',1)
prefix='| P5 native PAPER protection producer |'; rows=[s for s in t.splitlines() if s.startswith(prefix)]; assert len(rows)==1
t=t.replace(rows[0],'| P5 native PAPER protection producer | Root source/qualification + final_train_prepare PG; S9 cache history / win-naji; SAME PR174 | Remote49adb1e5/tree8463ddcd: exact product94dd retained, test85c616 fixes only two loop yields. Prior coherent PG7d544 RED8ea26/source held preserved; current49adb PG92342 running, native5 UNRUN. S0b source reviewe7a and Q2 R5fd2369 closed; tests5+7 UNRUN/cache-only; real callback/V2/phase OPEN. | Actual current PG result then Root bounded native5 release; current Claude H results/explicit source lease, apply reviewed candidates and qualify real integration. |',1)
old=next(s for s in t.splitlines() if s.startswith('- ٥ و٦ مفتوحتان. نجحت حالات الراوتر'))
t=t.replace(old,'- ٥ و٦ مفتوحتان. حالات الراوتر AnyIO٢٠ والاستعادة٣٩ ناجحة ومحفوظة. إصلاح انتظار مهمة الحماية مراجع؛ التأهيل رفض سطرين في اختباره وصُحّحا في49adb، والتأهيل الجديد جارٍ والخمس حالات لم تُشغّل. إصلاحا الاستعادة محفوظان ومراجعان، واختبارات تشغيلهما باقية. كلاودي يملك التقوية وتشخيص الخدمة؛ فحص صورة الحاوية جارٍ مع إخفاق حد توقف القراءة. الربط الكامل والنشر والقبول باقيان.',1)
rule='- Lifecycle tests obey the original nonzero-yield rule even for a fixed small cancellation loop. Before the first expensive pre-gate, inspect new loop waits with its literal/async-loop guards as well as Ruff; keep cancellation counts and assertions unchanged when fixing a refused zero-delay yield. A static refusal is not an observed target-hardware starvation result.'
a=text[agents]; marker='## 5. Before you stop (or when a usage limit is near)'; assert a.count(marker)==1 and rule not in a
a=a.replace(marker,rule+'\n\n'+marker,1)
l=text[ledger]; sep='|---|---|---|---|---|---|---|'; assert sep in l
rows=['| 2026-11-12 | Codex/Root | Two zero-delay waits in a fixed3 new cancellation loop violated existing lesson5 | Coherent PG8ea26ad9 refused before first native5 | Ruff and source review did not cover the separate loop guard | Exact two literals changed to1ms, assertions/product held; original literal guard plus current successor PG, no observed ARM-starvation claim | PR17449adb; test-yield-repair-v1 proofb1363294 |','| 2026-11-12 | Codex/Root and native5 preparation | Reused bounded outer inherited unpinned dynamic capture-source load and unbound saved AFTER bytes | Root source review refused before any native5 execution | Existing image-helper pin lesson not applied to inherited orchestration | Dedicated b9adc pins fullf344 before AST/exec and after, binds persisted AFTER to actual PG after_sha256; original05dd/prep17db preserved, shared tools unchanged | coherent-4744-v1/native5-caller-pin-repair-v1/REPAIR_PROOF.json64d28357 |']
l=l.replace(sep,sep+'\n'+'\n'.join(rows),1)
for p,t2 in ((hf,t),(agents,a),(ledger,l)):
    assert p.read_bytes()==raw[p],str(p)
    p.write_bytes(t2.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check'],['add','--','docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md'],['commit','-m','Record current retirement qualification and reviewed recovery candidates'],['push','origin','main']):
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True)
print(stamp)
