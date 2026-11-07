"""Record verified native result and the actual public-read lifetime boundary."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-installed-metadata-20261107'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def run(*args):
    return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
assert run('git','status','--porcelain') == ''
result_path = Q / 'installed-metadata-9c901-v1/RESULT.json'
summary_path = ROOT / '.cache/linux-gate/P6-INSTALLED-METADATA-9C901-ARM/run-0001/summary.json'
assert sha(result_path) == 'd8955a5906e7a364fb7ce0a08e5672c4062c4f1b49c7875250d6c671befc80ce'
assert sha(summary_path) == '790d518fa27a95c6a4a5c0c581d2d8670047b628eb3992c5d31784c3fee14c62'
result = json.loads(result_path.read_text(encoding='utf-8'))
summary = json.loads(summary_path.read_text(encoding='utf-8'))
assert result['state'] == 'QUALIFIED_INSTALLED_ARM_COMPONENT_ONLY' and result['exit'] == 0 and result['findings'] == []
assert result['source_before'] == result['source_after'] and result['packet_before'] == result['packet_after']
assert result['caller_sha256_before'] == result['caller_sha256_after'] == 'aa327f17bb886ca7bee4ba8139566ed113d59e34da3524c3fec9a3aed1fed283'
assert result['summary'] == summary and result['log_sha256'] == '8d51ad10578a18074917fba8ae1d74ea9a386e354d4a1f76916e69c036d17b35'
assert summary['verdict'] == 'GREEN' and summary['findings'] == [] and summary['namespace_removed'] is True and summary['complete'] is True
native = summary['root_control']
assert native['oracle_assertions'] == 15 and native['oracle_wait_status'] == 0 and native['cleanup'] == 'COMPLETE'
assert native['root_uid'] == [0,0,0] and native['root_gid'] == [0,0,0] and native['machine'] == 'aarch64' and native['python_version'] == '3.14.8'
assert (native['source_files'],native['package_files'],native['payload_files']) == (2411,161,8)
assert all(result[x] is False for x in ('phase_accepted','image_accepted','init_or_slot_accepted'))
disposition = {
    'state':'ROOT_ACCEPTED_INSTALLED_METADATA_COMPONENT_ONLY',
    'source_head':native['source_head'], 'result_sha256':sha(result_path),
    'canonical_summary_sha256':sha(summary_path),'raw_sha256':result['log_sha256'],
    'source_index_physical_zip_packet_caller_held':True,
    'native_assertions':15,'native_wait_status':0,'cleanup':'COMPLETE',
    'retired_namespace':summary['router']['run'],'retired_prefixes':native['removed_prefixes'],
    'independent_child_uid_receipt_claimed':False,'phase_accepted':False,
    'product_runtime_creation_accepted':False,'slot_or_initialization_accepted':False,
    'final_arm_image_accepted':False,
}
out = Q / 'ROOT_NATIVE_RESULT_DISPOSITION.json'
assert not out.exists()
out.write_text(json.dumps(disposition,indent=2)+'\n',encoding='utf-8')
read_contract = {
    'status':'TECHNICAL_DISPOSITION_BEFORE_OWNED_SOURCE_EDIT',
    'owner':'UID / existing PR134 continuation; Root reviewer / win-naji',
    'paths':['src/trader/sys/service/app.py','tests/unit/service/test_app.py'],
    'observed':'Real Store/schema grade and public Hub precede execution; execution currently precedes CoreServer, so absent native LIVE inputs also withhold lawful public reads.',
    'accepted':'Own and expose original authenticated public read server after genuine Store grade and public Hub, independently of optional execution roots. Existing no-pending-authority restriction applies to ENTRY/effects, not these original read verbs.',
    'conditions':['Actual peer UID verified before frame/provider; existing public grammar and unavailable effect ports preserved',
                  'Default health remains STARTING until actual execution root completes; no fabricated READY/RUNNING',
                  'Only precise known missing-native prerequisite may remain unavailable; integrity and corruption errors never hidden',
                  'Transfer all retained startup owners before awaits and physically retire them before Hub/Store/key closure',
                  'Legacy explicit test ports and real resource ownership remain; genuine default startup/read/effect/peer/stop checks required'],
    'PAPER_native_issuer':'Still missing; actual LIVE DurableRiskRepository/PreparedEntry/admission guards remain unchanged. No constructor/capture shell can be called executable completion.',
    'phase_accepted':False,
}
read_out=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/PUBLIC_READ_STARTUP_SUPPLEMENT.json'
assert not read_out.exists()
read_out.write_text(json.dumps(read_contract,indent=2)+'\n',encoding='utf-8')
path=ROOT/'docs/HANDOFF.md'
before=path.read_bytes()
text=before.decode('utf-8')
body=('ONE exact official installed-metadata ARM invocation is terminal GREEN on9c901713, full2412/ZIPf2d624c7 and projected2411, package161/payload8. '
    'Actual Root0/aarch64/Python3.14.8 oracle15 passed, wait0; original native judge GREEN with findings empty. '
    'All source/index/physical/archive/packet/caller before-after guards held. Cleanup COMPLETE: all seven owned prefixes and role-d056e3aa7dfbb7a35f919416045a1cdf namespace retired. '
    'Raw8d51ad10578a18074917fba8ae1d74ea9a386e354d4a1f76916e69c036d17b35; resultd8955a59/canonical summary790d518f; Root accepted this component in ROOT_NATIVE_RESULT_DISPOSITION.json. '
    'Ordinary20 and maintenance18 remain separately GREEN without replay; earlier three unknown namespaces remain untouched. '
    'No independently measured child UID receipt, product runtime mkdir, key/init/slot/final IMAGE or phase acceptance. '
    'E11 records its terminal branch result, then ordinary integrates into SAME PR140 codex/p6-arm-installed-role-control, followed by original integrated foundation gates/review/dependencies. '
    'Evidence .cache/p6-full-closure/native-installed-metadata-20261107.')
lines=text.splitlines(keepends=True)
count=0
for i,line in enumerate(lines):
    if line.startswith('- **P6 native ARM installed role control CURRENT '):
        lines[i]='- **P6 native ARM installed role control CURRENT (E11 author / Root reviewer / win-naji; PR140):** '+body+'\n';count+=1
    elif line.startswith('| P6 native ARM installed role control |'):
        lines[i]='| P6 native ARM installed role control | E11 author / Root reviewer / win-naji; PR140 | '+body+' |\n';count+=1
assert count==2
text=''.join(lines)
boundary=('Root reviewed the actual app, original CoreServer peer/public grammar, and PAPER consumed contract. UID continues its existing app.py/WHOLE test_app.py lease to expose lawful authenticated public reads after native Store grade+Hub independently of optional execution. '
    'ENTRY/effect authority remains unavailable and native-default health STARTING while its root is absent/pending. Exact missing prerequisite handling only; corruption remains fatal/held. '
    'All retained startup work must physically retire before Hub/Store/key close. No fake execution acceptance or LIVE-to-PAPER alias. '
    'Original PAPER native V3 risk/CAS/cash/prepared/restart issuer remains OPEN beyond capture/collector hooks. '
    'Technical evidence native-execution-prerequisites-20261107/PUBLIC_READ_STARTUP_SUPPLEMENT.json; branch claim precedes source.')
anchor='## Now (current entries only)\n\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'- **P5 independent authenticated public-read startup CURRENT:** '+boundary+'\n',1)
table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(table)==1
text=text.replace(table,table+'| P5 independent authenticated public-read startup | UID author / Root review / win-naji | '+boundary+' |\n',1)
summary_line=next(x for x in text.splitlines() if x.startswith('- ROOT ثبّت قرار'))
text=text.replace(summary_line,'- ROOT ثبّت قرار التحقق قبل التنفيذ. تخطيط الأوامر65 ناجح؛ إثبات الصلاحيات الرسمي على الراوتر15 ناجح والتنظيف مؤكد. ربط التنفيذ نجح13 من14 المعادة؛ حالة سجل الأمر المتبقية عند صاحبها للتشخيص، ولا إعادة للناجح. ٥ و٦ مفتوحتان حتى اكتمال التشغيل والقبول والنشر.',1)
assert path.read_bytes()==before,'shared HANDOFF changed; stop before overwrite'
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: record native metadata pass and public read startup contract'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
head=run('git','rev-parse','HEAD')
assert run('git','ls-remote','origin','refs/heads/main').split()[0]==head
print(json.dumps({'main':head,'native_component_disposition_sha256':sha(out),'read_contract_sha256':sha(read_out)}))
