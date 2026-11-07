from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).resolve().parent
r=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert r['state']=='RED_OR_HELD' and r['exit']==3
assert r['source_before']==r['source_after'] and r['packet_before']==r['packet_after']
assert r['caller_sha256_before']==r['caller_sha256_after']=='3409c7bfebd66ed1c625395fd73ba9b277867cf44a0c7876f23010772ed01ad3'
assert hashlib.sha256((Q/'P6-ROLE-BOOT-25242-ARM.log').read_bytes()).hexdigest()==r['log_sha256']=='49a09d2863f129f6c334d6d831cb42c2930e40aa0ec35b652fe3c76d1359def9'
status=(
 'ONE official current252423760 installed-role attempt is terminal RED/INFRA3, raw49a09d2863f129f6c334d6d831cb42c2930e40aa0ec35b652fe3c76d1359def9. '
 'Exact current source/index/all physical/frozen Git files/ZIP3f6cb1d2/packetd60128d6/caller3409c7bf held before and after. '
 'The authenticated native job reached run_installed_role and _RoleChildren.__init__, then the actual kernel returned ENOENT for /proc/self/task/29242/children. '
 'No ordinary35, job-leaf1 or public-kernel30 result is replayed/upgraded; coherent installed-source review17c87b9b remains only its bounded evidence. '
 'No official terminal summary or successful namespace retirement exists. This new attempt role-11dd50f56cf2ba379d53ce3b69f39a9a plus the two prior installed failures remain retirement UNCONFIRMED, never deleted/adopted/replayed. '
 'Evidence is .cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107/installed-purpose-25242-v2/RESULT.json and original raw log. '
 'E11 owns precise native census compatibility diagnosis and a claim-before-source remedy; ENOENT must never become an empty-child assertion. '
 'The source is released after its held terminal guards for that successor. Next: authenticate actual complete PID/PPID/birth census and preserve original Root/child lifetime/180-second timer/pidfd/retirement requirements before a changed-scope run. '
 'Current full gates, integrated acceptance, verified merges, final image/release/deploy and full5/6 remain open.'
)
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
record.update(ROOT,head,'docs: preserve native child-census failure and assign exact compatibility remedy',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |')],
 '- ROOT محاولة الراوتر انتهت بإخفاق محفوظ: ملف حصر الأبناء غير موجود في النواة. المصدر والحزمة ظلا متطابقين. أُسند تصحيح الحصر الفعلي لصاحب الحزمة، ولا قبول أو حذف لبقايا المحاولات دون إثبات.',True)
