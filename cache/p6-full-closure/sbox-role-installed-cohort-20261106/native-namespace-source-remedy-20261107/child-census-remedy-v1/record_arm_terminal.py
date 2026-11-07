from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent; ATTEMPT=Q/'native-arm-current-17e86-v1'
r=json.loads((ATTEMPT/'RESULT.json').read_text(encoding='utf-8'))
assert r['status']=='QUALIFIED_NATIVE_CHILD_CENSUS_COMPONENT_ONLY' and r['exit']==0 and r['findings']==[]
assert r['source_before']==r['source_after'] and r['projection_before']==r['projection_after']
assert hashlib.sha256((ATTEMPT/'native.log').read_bytes()).hexdigest()==r['raw_log_sha256']=='ab0e29321fec3dea153f6522addc4ea3fa909b507611664948e25ef171146d2a'
s=r['summary']; assert s['verdict']=='GREEN' and s['complete'] is True and s['router']['removed'] is True
assert s['steps']['pytest-B']['report']['outcomes']=={'passed':9}
status=('Actual official current-head ARM census9 is terminal strict9 PASS/no skip/deselection/failure on17e86d232, rawab0e29321fec3dea153f6522addc4ea3fa909b507611664948e25ef171146d2a. '
 'Native aarch64/Python3.14.8, current full2410 Git/ZIPe7db8a9d, source/index/all physical/frozen files and caller5f192557 held before and after. Original snapshot2409 has only bootstrap.toml exclusion, complete GREEN/all steps0 and own run removed. '
 'Summary.head unknown is qualified through the exact original source/pack/target/fetch/cleanup chain plus held local Git identities; no invented retained tar/per-entry target hash receipt. '
 'Source0ee9d5b22/product9911ab69/testbb4e714a also has actual x86 strict9 PASS/raw46c0bd75, and Root integrated whole component review5847998c is CLOSED0. '
 'Native ECHILD prevents pre-existing/hidden child adoption; actual procfs/PID/PPID/birth census handles this kernel without per-task children file. Original waitpid-before-kill, final ECHILD, subreaper/timer/pidfd/retire methods and every old test remain exact. '
 'Evidence: .cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107/child-census-remedy-v1/native-arm-current-17e86-v1/RESULT.json. '
 'The census prerequisite is delivered, not installed Role acceptance. Last installed raw49a09d28 plus earlier two failures stay RED and all three namespace retirements UNCONFIRMED, no cleanup/adoption/replay. '
 'Afterguards now release the source for docs-only result and a coherent current source packet/caller preparation. E11 must rebind the real unchanged payload bytes/current full source, preserving old metadata; Root reviews/pins/releases ONE changed-source installed attempt before invocation. '
 'Original PR142 whole gate4531 remains separate/running. Full current gates/integrated acceptance/verified merges/final image/release/deploy and full5/6 remain open.')
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
out={}
for work in (ROOT/'.claude/worktrees/p6-arm-installed-role',ROOT):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
    out[str(work)]=mod.update(work,head,'docs: record strict router child census pass and advance source-bound installed check',[
     ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
     ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |')],
     '- ROOT نجح حصر العمليات على الراوتر:تسع حالات بلا إخفاق أو تخطٍّ، مع ثبات المصدر وتنظيف الجولة. الحزمة تتجه لمحاولة التشغيل الفعلية من المصدر المصحح؛ لا قبول نهائي للمرحلتين بعد.',True)
(Q/'ARM_RESULT_RECORDS.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
