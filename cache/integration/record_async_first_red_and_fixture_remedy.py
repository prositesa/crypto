from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
actual=json.loads((R/'.cache/async91d-first/RESULT.json').read_text(encoding='utf-8'))
report=actual['actual_report']
assert actual['source_head']=='91d17a5768ad3033c771d94dfdac354fb5924677'
assert actual['original_exit']==1 and actual['after']==actual['monitor_errors']==actual['own_remaining_containers']==[]
assert report['outcomes']=={'failed':1,'passed':35} and report['skips']=={} and report['deselected']==0
assert len(report['failures'])==1 and report['failures'][0]['fingerprint']=='53dc0aaa742c9cb2c4f32ea8f51d2d788cb747fb2237de116a41ea287b9160ab'
assert actual['raw_log_sha256']=='adcc00ea5e13fa8a3ca2dc61cc58a291324363fce2d662748d4e1decea18e6cc'
assert all(value=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba 0:0' for value in actual['own_observed_container_images_and_users'].values())
proof=actual|{'qualified_actual_RED_observation':True,'cause':'new fixture expected is identity at original dispatch.py273 canonical DATA reconstruction; no product failure at that assertion','original35_preserved_no_replay':True,'new_K3_review_finding':'separate successor required; not mixed into failed1 fixture remedy'}
(Q/'ACTUAL_FIRST36_RED_QUALIFICATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
name='tests/unit/execution/test_async_native_publication.py'
old=subprocess.check_output(['git','show','91d17a576:'+name],cwd=W).decode('utf-8')
new=(W/name).read_text(encoding='utf-8')
needle='            assert machine.claims[0][0] is final\n'
replacement='            # The original dispatcher reconstructs validated DATA before TX2.\n            # This clone keeps every field; actual Task/owner identity is separate.\n            assert machine.claims[0][0] == final\n            assert machine.claims[0][0] is not final\n'
assert old.count(needle)==1 and new==old.replace(needle,replacement)
for path in ('src/trader/execution/engine.py','src/trader/execution/tools.py','src/trader/execution/system.py','tests/unit/execution/test_async_slice_lifecycle.py','tests/hardening/h5/rows/exec.json'):
    assert (W/path).read_bytes()==subprocess.check_output(['git','show','91d17a576:'+path],cwd=W)
for args in [[str(R/'.venv/Scripts/ruff.exe'),'format','--check',name],[str(R/'.venv/Scripts/ruff.exe'),'check',name],[str(R/'.venv/Scripts/mypy.exe'),'--strict',name]]:subprocess.run(args,cwd=W,check=True)
p=W/'docs/HANDOFF.md';prior=p.read_bytes();lines=prior.decode('utf-8').splitlines()
status=('Originalfirst36 source91d strict35PASS1newfixtureFAIL/rawadcc00ea/all2478+ZIP322700ba/source/index/allphysical/caller/imageguards/CID0 retained. Solefailednewtest asserted TX2packet is TX1record, but ORIGINAL unchanged dispatch.py273 reconstructs DispatchRecord.from_body; fixture-only remedy now asserts exactDATA equality plus distinct identity, originalTask/owner/deadline assertions unchanged. Productthreefiles/otherwhole-test/execrows exact91d. Newtest Ruff/format/strictmypy PASS; ONLYfailed1 successor native next, no35replay/fresh36. Separate integratedreview source-proven K3 post-await gap for slice-only/SYSTEMpublication and asyncclaim mustbeaddressed after this fixture-only run; current source NOT READY despite35passes. CLAIM SUPPLEMENT BEFORE PRODUCT EDIT: Root additionally owns execution/dispatch.py only optionaloriginaluncertainty-port post-async-TX2 guard and new controls in existingownedtestfiles; nativeguard is refusal only, never callerboolreceipt/permission. Preserve actualdeadline, canonicalclone, SENT-beforePOST and CREATED-onlyO2; lateSENT neverO2. Onecoherent source/inverse/affectednative and finalbatchreview required. New sharedlesson24 tracks DATAclone-vs-owneridentity, not guardweakening. FullnativePAPER/ARM/gates/MAIN/factory/5/6 OPEN.')
for i,x in enumerate(lines):
    if x.startswith('- **ROOT native async publication seam CURRENT:**'):lines[i]='- **ROOT native async publication seam CURRENT:** '+status
    if x.startswith('| Native async publication seam |'):lines[i]='| Native async publication seam | Root01a187fc / win-naji | '+status+' |'
i=lines.index('## Summary for the user')
lines.insert(i+2,'- الفحص الجديد٣٥ ناجح وحالة اختبار واحدة فشلت بسبب توقع هوية نسخة التحقق؛ إصلاحها يغيّر الاختبار فقط وإعادتها وحدها باقية. المراجعة كشفت فحص ساعة بعد الانتظار مطلوبًا في نسخة لاحقة؛ لا جاهزية من النجاح الجزئي.')
assert p.read_bytes()==prior;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--',name,'docs/HANDOFF.md'],['git','commit','-m','test: distinguish canonical dispatch DATA clone from native owner identity'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
