from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
repo = root / '.claude/worktrees/wf_9d669769-6a3-9'
evidence = root / '.cache/p6-full-closure/runtime-transport-policy-v1'
native = evidence / 'native-first'
ordinary = json.loads((native/'P6-RUNTIME-POLICY-FIRST-fd4-result.json').read_text(encoding='utf-8'))
image = json.loads((native/'P6-IMAGE-POLICY-ROOT-FIRST-fd4/result.json').read_text(encoding='utf-8'))
safe = json.loads((native/'P6-SAFEBOX-POLICY-ROOT-FIRST-fd4/result.json').read_text(encoding='utf-8'))
context = json.loads((root/'.cache/p6-full-closure/image-context-v1/actual-arm-context-runtime-policy/result.json').read_text(encoding='utf-8'))
assert ordinary['qualified'] and ordinary['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':244}
assert image['qualified'] and len(image['reports'])==6
assert not safe['qualified'] and safe['exit']==1
assert context['qualified'] and context['output_count']==22
note = ('Policy fd41/1895/ZIP699591d8 FIRST B244PASS0other/raw292e0d59; actualRootIMAGE6cases/12controlsPASS/raweea5de6b. SafeBoxRootRED1/raw65dd7995: fixture write+restoredmtime completed in same kernel ctime tick, old assertion ctime!=before failed BEFORE reader refusal; source not yet qualified. ROOT claims ONLY test_transport_policy._write_and_restore_mtime bounded real-clock scheduling repair, keeping all assertions and production policy bytes; original failure preserved. ActualARMwheelDATA cleanfd41 context22/reproducible2/beforeafterheld; no ARMexecution/imagebuild/targetacceptance. Three disjoint workers RUNNING: Corecontrol2newpaths, IMAGEprojection4newpaths, SI7charter3newpaths; ownership parallel-closure-20261030/ownership.json/claim070984013. ROOT integrates published PR49 exact060b into PR48 only, not main; merge-tree identifies MF/scope_sb/tripwires conflicts, preserve both sides/grants/pins and qualify changed inputs. Whole6OPEN; 6then7then8, no Kimi message.')
handoff=repo/'docs/HANDOFF.md'
lines=handoff.read_text(encoding='utf-8').splitlines()
i=next(i for i,l in enumerate(lines) if l.startswith('- **P6 integrated startup CURRENT CLAIM'))
lines[i]='- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** PR48 sourcefd41/docs070984013. Corelink IR08 repairedfc826/f75: actualB8PASS/raw404ccf1f, original1FAIL retained; samebatch dispositionpending. IR01-IR07closed in existing review314e9f82; wholephase review remainsOPEN. Main4ff integration B43+architectureB5 qualified; prior320/62 and Root/Windows proofs retained per task rows, not re-summed or replayed. '+note+' Remaining actual producers: SI5composition; SI7 approvedcharter/authenticatedTX; SI9 confirmedrelease/dbseq/export; officialaccount HOME/control/STATUS/canary; protected installedpins/sharedprojection; RuntimeInputs factory; currentwheel/offlinepayload; nativeARM root/P0/container/C8-C14/fullgates/mutations/verifiedmainmerges/release/deploy. Exactnext: repair failed fixture only and qualifyRoot reader; integratepublishedSI5 while workers API-preflight then disjointsource; continuing integrated review after source/proofs.'
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:'))
lines[i]='- 2026-10-30: شُغّل ثلاثة مساعدين داخل السادسة بملفات منفصلة. نجح244فحصًا و12شاهدRootللصورة؛ فشل شاهدSafeBoxلأن التعديل وقع داخل نبضة الزمن نفسها، وحُفظ إخفاقه لإصلاح توقيته دون تخفيف التأكيد. سياق البناء22ملفًا مؤهل للتغليف فقط؛ قبول المرحلة والنشر مفتوحان.'
i=next(i for i,l in enumerate(lines) if l.startswith('| P6 IMAGE transport policy and trusted startup budgets |'))
lines[i]='| P6 IMAGE transport policy and trusted startup budgets | ROOT01a187fc / win-naji; PR48fd41 | '+note+' |'
handoff.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(evidence/'first-results-checkpoint.json').write_text(json.dumps({'note':note,'ordinary':ordinary['log_sha256'],'image':image['log_sha256'],'safe_red':safe['log_sha256'],'safe_source_unchanged':True,'fixture_repair_claimed':True},indent=2)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): record policy proofs and claim failed custody fixture repair'],['git','push','origin','claude/p6-attestd-runkinds']):
    subprocess.run(argv,cwd=repo,check=True)
