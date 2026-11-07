from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/p6-sbox-role-bootstrap'
q=Path(__file__).resolve().parent
def git(work,*args):
    return subprocess.check_output(['git',*args],cwd=work,text=True,encoding='utf-8').strip()
assert git(tree,'rev-parse','HEAD')=='db228d82d6cb3bd5900e782565c3baec5ee21de2'
assert not git(tree,'status','--porcelain')
claim={'status':'CLAIMED_BEFORE_SOURCE_EDITS', 'owner':'Root01a187fc / win-naji; E11 later independent integrated reviewer',
 'branch':'codex/p6-sbox-role-bootstrap / existing PR131 continuation',
 'base':git(tree,'rev-parse','HEAD'),
 'source_files':['deploy/router/supervisor_image.py','NEW tests/unit/deploy/test_image_channel_profile.py'],
 'source_sha256':hashlib.sha256((tree/'deploy/router/supervisor_image.py').read_bytes()).hexdigest(),
 'effective_plans':{name:hashlib.sha256((root/path).read_bytes()).hexdigest() for name,path in {'SI':'.cache/si-design/PLAN.md','Linux':'.cache/linux-design/PLAN.md'}.items()},
 'goal':'Produce the actual protected expected-peer/limits policy for the keyless Core read/stream native opener. Transport policy is DATA and is not active-slot, phase, consent or trading approval.',
 'fixed_contract':{'directory':'/run/trader-sbox-channel','owner':'root0:core1001','directory_mode':'0750','file':'policy.json','file_mode':'0440','lock':'Root-only single-link policy.lock under same exclusive publication transaction','format':'trader.sbox-channel-policy.v1','endpoint':'/run/trader-sbox/sbox.sock','peer_mode':'uid','peer_uid':1010,'frame_timeout_ms':1000,'reply_cap_bytes':65536,'purpose':'read-stream','producer':'actual same local Root image supervisor boot/PID/birth/PID-namespace; held native Kernel observation, not caller role'},
 'limits_source':'Existing SI5 peers.toml fixes UID/path/frame budget and cap; tests compare normative image matrix. No new connect timeout/default: Core derives that cap from actual registered exec.gate.read_timeout_ms/current absolute deadline.',
 'lifetime':'Only genuine normal Core declaration after existing image/lifetime gates; no publication in maintenance/HELD, no role-marker-to-slot inference. Physical protected ancestry/owner/mode/nlink/held identity, canonical bounded record, original native Root identity and nonblocking owned lock. Withdraw only own confirmed bytes/inode under same retained transaction; preserve foreign/newer/uncertain data and fail closed. No stop/signal/adoption/credentials.',
 'consumer_owner':'UID owns sbox_channel.py/runtime config/default factory; exact format is handed over before edits. No edits to those paths, Claude runtime/admin leases, Gate or immutable running worktrees.',
 'preserve':'Existing PR131 x86 maintenance Role and source guards remain historical qualified component evidence; new source needs meaningful checks, actual native qualification, integrated review/current full gates before merge. Existing PR140 and142 running source/images untouched.',
 'target_action':False,'phase_accepted':False}
(q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
status=('Root now owns the concrete immutable IMAGE expected-peer policy producer needed by UID native read/stream composition. '
 'Claim before edits: .cache/p6-full-closure/native-image-channel-profile-20261107/CLAIM.json. '
 'Source lease is supervisor_image.py plus new whole test_image_channel_profile.py on the existing PR131 branch, based on clean db228d82. '
 'The fixed Root-owned policy binds actual local supervisor boot/PID/birth/namespace and native publication lifetime; it provides only expected UID1010 and normative SI5 frame limits. '
 'It never asserts active slot, consent, phase readiness or LIVE. No new timeout default; genuine registered read timeout stays with UID. '
 'UID owns the disjoint opener/config consumers; Claude owns Store startup API. '
 'Earlier actual x86 maintenance Role PASS af418182 and its source/image/custody proof remain bounded historical evidence, not acceptance of this new producer. '
 'Exact source/runtime controls, actual native qualification, full current gates, integrated review, verified merge and release/deploy remain open. '
 'No router/product/credential/power actions are taken by this source claim.')
for work in (tree,root):
    record.update(work,git(work,'rev-parse','HEAD'),'docs: claim native image channel policy producer before source edits',[
    ('- **P6 actual sbox role bootstrap CURRENT','- **P6 actual sbox role bootstrap CURRENT (Root01a187fc / win-naji; PR131 DRAFT):** '+status),
    ('| P6 actual sbox role bootstrap |','| P6 actual sbox role bootstrap | Root01a187fc / win-naji; PR131 DRAFT | '+status+' |')],
    '- ROOT بدأ استكمال مصدر الصلاحيات الذي يحتاجه ربط قراءة الخزنة، على ملفات مستقلة عن عمل كلاودي وباقي الفريق. هذا تنفيذ متبقٍ؛ الإغلاق النهائي يحتاج فحوصه والنشر والقبول.',True)
