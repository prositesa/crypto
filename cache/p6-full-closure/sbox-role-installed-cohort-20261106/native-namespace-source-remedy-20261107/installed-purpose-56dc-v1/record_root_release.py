from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
CALLER='fb93117267edc8d84e8af0406916eb9f5275b575b0885533e7b4ad6b203dae26'
assert hashlib.sha256((Q/'run_installed_once.py').read_bytes()).hexdigest()==CALLER
assert not (Q/'ATTEMPT_STARTED.json').exists()
assert hashlib.sha256((Q/'ROOT_COHERENT_SOURCE_REVIEW_56DC.json').read_bytes()).hexdigest()=='424035a7ede4d0333777595e39c8b4636be1d91ccee32f27226a2648b78402b4'
release={'status':'ROOT_FINAL_CALLER_REVIEW_CLOSED_ONE_FIXED_INSTALLED_ATTEMPT_RELEASED','owner':'Root01a187fc / win-naji','source_head':'56dc0bb0edeed822e3e54732cf77e7acbd966e71','caller_sha256':CALLER,'packet_sha256':'97231f20b2e98ff9adade9e2c737293b5beaac1980aaa5e9ff3bee72dab00dc8','source_zip':'07c1c16877c34d90fffa6fa410e28ea6c2040dae984a13e412ee5d1892d66f68','current_source_packet_review':'424035a7ede4d0333777595e39c8b4636be1d91ccee32f27226a2648b78402b4','basis':'Actual census9 each x86/ARM with strict native ECHILD/PPID/birth controls; current56 source differs from0ee/17 only HANDOFF. Historical859 native35 and252 relation labelled historical; actual current56 relation is separately pinned.','review':'Whole caller delta from previously reviewed252: only actual pins/paths/current label/current coherent proof + census prerequisite. Original fixed official parser/source/Root fence/180timer/pidfd/ownedcleanup/attempt fence/independent afterguards unchanged.','operation':'ONE existing official router-pytest --root-control sbox-installed-role on trader-test only; no retry/sweep/adoption/general Root API','previous_failures':'Three previous installed attempts remain RED with retirement UNCONFIRMED; no namespace deletion/adoption/relabelled success','phase_accepted':False,'production_deployment_released':False}
(Q/'ROOT_RELEASE.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
status=('Root independently closed the coherent current56dc0bb0e installed-component source/packet review with zero findings, receipt424035a7. '
 'Actual current full2410 Git/ZIP07c1c168/ordered inventory96951c0b/all164 artifact inputs/seven unchanged payload bytes are rederived. Original fixed Gate/namespace/kernel/native Root guards remain exact except the separately reviewed strict census producer. '
 'Census0ee has actual strict9 PASS each on x86 and ARM17e86/raw46c0bd75/ab0e2932, Root review5847998c CLOSED0; current56 changes only docs afterward. '
 'Final fixed callerfb931172 is reviewed and RELEASED for ONE official trader-test installed purpose, label P6-ROLE-CENSUS-56DC-ARM, packet97231f20. '
 'Historical859 ARM35 and old252 relation remain explicitly historical; current56 proof is independently pinned, no relabelled old receipts. The actual source/payload/index/physical-file/caller guards, original180 timer/pidfd/native Root/retirement and one-attempt fence remain mandatory. '
 'All three earlier installed failures remain RED with namespace retirement UNCONFIRMED; no cleanup/adoption/replay. Long-path/host preparer failures were preserved before target invocation, not erased or labelled success. '
 'Next: ONE actual changed-source installed component attempt, retain terminal/afterguards before source edits. Evidence .cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107/installed-purpose-56dc-v1/ROOT_RELEASE.json. '
 'No Root Role/factory/slot/phase/deploy acceptance yet. PR142 original whole gate4531 is separate/running; current full gates/integrated acceptance/verified merges/final image/release/deploy and full5/6 remain open.')
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
mod.update(ROOT,head,'docs: release final source-bound installed-role check after native census qualification',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |')],
 '- ROOT اكتملت مراجعة المصدر المصحح وحزمته، وأُجيزت محاولة تشغيل الصلاحيات الرسمية بعد نجاح فحص الحصر على الراوتر. النتيجة التالية ستكون من التشغيل الفعلي؛ إصلاح معطيات الحساب مستمر بالتوازي.',True)
