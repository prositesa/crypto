from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
CALLER = '3409c7bfebd66ed1c625395fd73ba9b277867cf44a0c7876f23010772ed01ad3'
assert hashlib.sha256((Q/'run_installed_once.py').read_bytes()).hexdigest() == CALLER
assert not (Q/'ATTEMPT_STARTED.json').exists()
release = {
    'status': 'ROOT_FIXED_CALLER_REVIEW_CLOSED_RELEASED_ONE_ATTEMPT',
    'reviewer': 'Root01a187fc / win-naji',
    'caller_sha256': CALLER,
    'head': '25242376052d3adaa63b7fa4918c9b5525645a02',
    'packet_sha256': 'd60128d63d5897098a150f8ae86e4f787b012ed8e74d02b64f026ed72d08e5c8',
    'scope': 'ONE original official router-pytest sbox-installed-role attempt, test container only',
    'readonly_preflight': 'PASS: current 2410 physical Git/frozen files, index, ZIP, 164 artifact inputs/seven payloads, original closed parser',
    'old_native35_basis': '859dd2cfff3fb5925b99cfb1a58686af33fd8a19, original raw false retained; Root disposition a8a54a6a and current exact relation 17c87b9b pinned',
    'whole_delta_review': 'Only current paths/head/ZIP/packet/script pins/counts/new label and explicit OLD859 receipt source + current relation. main/attempt fence/timer/pidfd/Root/custody/cleanup are unchanged.',
    'retained_failures': 'Both prior installed attempts remain RED, retirement UNCONFIRMED, never adopted/deleted/replayed',
    'source_frozen_during_run': True,
    'phase_accepted': False,
    'deploy_authorized_by_this_receipt': False,
}
raw = (json.dumps(release, indent=2)+'\n').encode('utf-8')
out = Q/'ROOT_CALLER_RELEASE.json'
assert not out.exists()
out.write_bytes(raw)
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec)
spec.loader.exec_module(record)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
status = (
 'Root independently closed the coherent installed-component source review on 252423760 with zero findings, receipt 17c87b9b. '
 'The corrected job leaf has 1 PASS and public-kernel metadata has 30 DATA PASS; actual Root/PID/birth/ns/pidfd/timer/retirement guards are unchanged. '
 'ONE new fixed caller SHA3409c7bf is now reviewed and RELEASED for official trader-test ARM purpose sbox-installed-role, label P6-ROLE-BOOT-25242-ARM. '
 'Read-only preflight held all 2410 physical/frozen Git files, index, ZIP3f6cb1d2 and packetd60128d6; native projection expects 2409 with only the original bootstrap secret-name exclusion. '
 'Old859 native35 is explicitly bound to its original head and disposition a8a54a6a plus current source relation17c87b9b, never relabelled or replayed. '
 'Caller release is .cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107/installed-purpose-25242-v2/ROOT_CALLER_RELEASE.json. '
 'Next is this ONE actual official invocation, then retain its native terminal outcome and afterguards before recording branch changes. '
 'Both previous installed failures remain RED with retirement UNCONFIRMED; no cleanup/adoption/synthesis/replay. '
 'The PR140 source stays immutable. Parent/full-gate/integrated-review/verified-merge/image/release/deploy and full phase acceptance remain open.'
)
record.update(ROOT,head,'docs: release exact fixed installed-role caller for one native attempt',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |')],
 '- ROOT راجعت ملف التشغيل الجديد وثبتّ تطابق المصدر والحزمة. أُجيزت محاولة واحدة للفحص الرسمي على حاوية الاختبار في الراوتر؛ النتيجة لم تصدر بعد، والمحاولات السابقة محفوظة.',True)
print(json.dumps({'release_sha256':hashlib.sha256(raw).hexdigest(),'caller':CALLER}),flush=True)
