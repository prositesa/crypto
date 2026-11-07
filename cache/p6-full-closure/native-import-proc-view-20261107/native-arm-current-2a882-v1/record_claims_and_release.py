from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).resolve().parent
assert hashlib.sha256((Q/'run_once.py').read_bytes()).hexdigest()=='9cae333dd3b0c737c66aee07f76386d32c4acc956dd165a89d01554e13c06d96'
assert not (Q/'ATTEMPT_STARTED.json').exists()
record={
 'status':'CLAIM_AND_ONE_FIXED_NATIVE_CALLER_RELEASE_BEFORE_EXECUTION',
 'proc_arm':{'owner':'Root01a187fc / win-naji','head':'2a882ebfe4d6e3f0e74df437b561975b96563f9f','caller_sha256':'9cae333dd3b0c737c66aee07f76386d32c4acc956dd165a89d01554e13c06d96','official':'router-pytest --leg B --label P6-IMPORT-PROC-2A882-ARM -- tests/unit/deploy/test_safebox_proc_metadata.py','expected':'27 strict native ordinary cases, no Root import authority','projection':'2416 full Git -> 2415, only original bootstrap.toml secret-name refusal; original Gate/source/target/fetch/cleanup chain SHA4cf03430, held source guards before/after; no fabricated retained tar digest','review':'E11 whole source/data9ee6c76d, same current product/test as25d3'},
 'census_claim':{'owner':'E11 author / Root reviewer / win-naji','branch':'codex/p6-arm-installed-role-control','files':['scripts/linux_si9_root_control.py','tests/unit/scaffold/test_linux_si9_root_control.py'],'scope':'Actual fixed native /proc PID/PPID/birth census where per-task children file is unavailable. Original waitpid unreaped-child signalling ownership, final native ECHILD, single-thread/subreaper, native procfs/ns/held-named checks, positive PID/birth, timer/pidfd and retirement remain strict. Before enabling, native ECHILD must prove no prior child. No ENOENT/denied/malformed/partial/changed=>empty; no general Root/caller path/PID API. Preserve every prior unknown namespace.'},
 'scope_claim':{'owner':'Root01a187fc / win-naji','branch':'codex/p5-native-channel-scope','base':'6b7aafb1259645126573b8119865c440408c4a5a','files':['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'],'scope':'Only two exact SCOPE-NET findings for existing actual E17 sbox_channel socket metadata import and fixed AF_UNIX read/stream open, with exact companion tripwires. Scanner unchanged, no new remote/write/secret/process/slot/GO-LIVE authority. P5 AM5 2160/2181/2182 and SI4/SI5; no safebox MANIFEST change justified. Integrates same PR134 continuation, no new goal/PR/memory.'},
 'phase_accepted':False,
}
p=Q/'ROOT_CLAIMS_AND_ARM_RELEASE.json'; assert not p.exists(); p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('handoff',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
path=ROOT/'docs/HANDOFF.md'; lines=path.read_text(encoding='utf-8').splitlines(); prefixes=['- **P6 native ARM installed role control CURRENT','| P6 native ARM installed role control |','- **P6 SI9 authenticated initialization and recovery CURRENT','| P6 SI9 authenticated initialization and recovery |','- **P5 E17 restored execution inputs CURRENT']
changes=[]
for prefix in prefixes:
    rows=[l for l in lines if l.startswith(prefix)]; assert len(rows)==1,(prefix,len(rows))
    if prefix.startswith(('- **P6 native ARM','| P6 native ARM')):
        suffix=' SUPPLEMENTAL CLAIM BEFORE SOURCE: E11 owns ONLY linux_si9_root_control.py and its whole existing scaffold test for a fixed full native PID/PPID/birth census. Retain original waitpid-before-kill, final ECHILD, actual procfs/ns/source identity, subreaper/timer/pidfd; preflight native ECHILD before enabling. Missing kernel interface never means empty. Root remains independent reviewer; no prior namespace is adopted/deleted.'
    elif prefix.startswith(('- **P6 SI9','| P6 SI9')):
        suffix=' ROOT ARM RELEASE: ONE caller9cae333d on exact current2a882/ZIP66b33378 for official ordinary legB27 is released. Expected full2416 to native2415 with original bootstrap.toml exclusion; held all-physical/index/ZIP/source guards and original source-chain qualification, no invented tar hash. No Root import proof. Source stays immutable until terminal afterguards.'
    else:
        suffix=' ROOT COMPANION CLAIM BEFORE SOURCE: ONLY tests/architecture/rules/scope.py and tests/architecture/test_tripwires.py on temporary codex/p5-native-channel-scope based6b7aafb12. Add two exact E17 SCOPE-NET findings for sbox_channel.py socket metadata and fixed local read/stream opener, with closed companion tripwires; scanner stays unchanged and no remote/write/secret/process/slot authority is granted. Applicable P5 AM5 and SI4/SI5. UID keeps all original source files; no concurrent file editing. Same PR134 continuation, no new PR/memory.'
    old=rows[0]; changes.append((prefix,old[:-2]+suffix+' |' if old.startswith('|') and old.endswith(' |') else old+suffix))
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
mod.update(ROOT,head,'docs: claim precise census and scope repairs and release native proc-view leg',changes,
 '- ROOT تسليم واضح بلا تداخل: فريق الصلاحيات يصلح حصر العمليات، وأنا أجهز تصريح الاتصال المحلي المحدد وأشغّل فحص عميل الخزنة على الراوتر. اجتازت سياسة الاتصال الحالات العشر الجديدة؛ قبول المرحلتين ما زال مفتوحًا.',True)
