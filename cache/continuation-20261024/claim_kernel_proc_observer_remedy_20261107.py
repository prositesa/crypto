from pathlib import Path
import hashlib
import json
import importlib.util
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
base=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
facts=base/'proc-directory-facts-20261107/attempt-0001/RESULT.json'
b=json.loads(facts.read_text(encoding='utf-8'))
o=b['observation']
assert b['native_exit']==0 and o['is_procfs'] is True and o['proc_root_owned'] is False
assert o['proc_open'][3:5]==[65534,65534] and o['uids']==[0,0,0]
p=base/'namespace-preflight-v1/v3';p.mkdir(exist_ok=True)
claim={
 'status':'ROOT_CLAIMED_KERNEL_PROCFS_OBSERVATION_REMEDY_BEFORE_EDITS',
 'owner':'UID author / Root observer integration / win-naji',
 'files':['probe_native.py','run_probe_once.py','SOURCE_READY.json'],
 'base':'Preserve V1/V2 bytes and both failed attempts. Continue immutable adbd transport/read-only fixed metadata purpose.',
 'evidence':{'public_facts_result_sha256':sha(facts),'native_raw_sha256':b['raw_sha256'],'proc_device':32,'proc_inode':1,'proc_native_owner':[65534,65534],'native_resuid':[0,0,0],'native_resgid':[0,0,0],'procfs_magic':40864,'all_observed_identity_fields_stable':True},
 'cause':'Original observational helper wrongly requires ordinary Root0 custody on the kernel procfs root. The native directory is actual procfs, read-only to group/world, stable held identity, but reports UID/GID65534 while process is truly Root0. This does not by itself prove why that mapping occurs.',
 'effective_inputs':'SI7298b6ec and Linux39918b4d unchanged; no new product capability or Root authority.',
 'exact_remedy':'Treat fixed kernel procfs directory/sysctl/config observations as kernel-produced public metadata, not ordinary Root-owned artifact custody. Require actual PROCFS magic, held native identity/path and unchanged actual ownership/mode; record actual owner without coercing it to0 or inventing a default. Keep own-process/proc namespace link Root/birth/PID binding, all ordinary root/scratch/run/staging/upload Root0/single-link/mode/hash checks, actual process Root0 and every other guard unchanged. No generic caller switch or UID fallback.',
 'scope':'Metadata observer only. No production Root/Guard/namespace policy edits, no chmod/chown/mount/RouterOS action. No dropped physical custody guard or invented namespace ID/config capability.',
 'reads':'Same original fixed self proc/ns/timens_offsets/config.gz and original five staging/upload files. No extra process scan/credential/env/cmdline/product paths.',
 'next':'Author coherent metadata-only adapter, declare exact proc classification and before/after ownership observations; freeze actual inverse and local controls. Root checks exact source then one fixed observer attempt. No automatic retry or candidate run.',
 'phase_accepted':False,'process_retirement':'UNCONFIRMED','namespace_retirement':'UNCONFIRMED',
}
f=p/'CLAIM.json';assert not f.exists();f.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
ns=('The fixed public directory observation succeeded: native procfs has device32/inode1, owner65534:65534 and mode0555 while the actual process has Root0 credentials. '
    'Every observed identity comparison was stable. This explains the metadata reader refusal; it does not prove the cause of the UID mapping or approve a time capability. Evidence: proc-directory-facts-20261107/attempt-0001/RESULT.json. '
    'Root claims the metadata-only V3 adapter under namespace-preflight-v1/v3/CLAIM.json. UID will classify actual kernel procfs metadata separately from ordinary Root-owned files, record its real owner and preserve native filesystem/held-identity checks. '
    'Process Root0/PID/birth, own-process namespace checks and every physical staging/upload custody guard stay required. No product Root policy, permissions, mounts or RouterOS changes are authorized. '
    'The earlier failures remain unqualified and original process/namespace retirement remains UNCONFIRMED. Next: freeze the corrected observer and collect actual kernel feature/census evidence once.')
peer=('The exact corrected contract-v2 native group ran on41799. It remains RED: rawad7d0187. All new second-request refusal/held-risk controls passed internally, then the existing QUERY NEW->ACKED assertion failed. No closed group report was produced; foreign/corrupt cases did not execute. '
      'The original source/archive/image and owned-container cleanup checks held. P6 is tracing actual adoption producers: UNKNOWN emits ADOPT and TWO_STABLE_READS, while observed() publishes ACKED only when no effects remain. '
      'Do not remove obligations, adjust timestamps blindly, fabricate evidence or replace the ACK expectation to hide an operational gap. Reuse an existing real producer if present; otherwise claim one cohesive consumer/wiring repair before source changes. '
      'UID source/driver review remains closed for41799, not native acceptance. Full production composition, gates, merge, release and Phases5/6 remain open.')
private=('PR142 source8364 carries the private-source remedy, main81a and current containment parent128. The old Root/ordinary passes remain bounded reusable evidence. '
         'The two inherited H5 authority anchors were repaired and independently reviewed; production authority and all other catalogue rows are unchanged. '
         'Architecture13 and current H1-H5 are actually running on frozen2415/ZIPf7f06750 (sessions23555 and85514). Their shared branch identity is held until both checks finish. Root records any earlier terminal result on canonical main without invalidating the remaining run. '
         'No new terminal result, full gate, parent acceptance, verified merge, startup/import/init/slot or release acceptance is claimed.')
m.update(R,head,'docs: record native proc facts and preserve peer adoption failure',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / UID observer author / win-naji; PR140 DRAFT):** '+ns),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / UID observer author / win-naji; PR140 DRAFT | Actual procfs owner65534 differs from real Root0 credentials. Metadata-only adapter claimed; physical custody guards stay. Earlier role/process retirement remains unconfirmed. |'),
 ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT):** '+peer),
 ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT | Contract-v2 native RED on41799 at QUERY NEW->ACKED. Genuine B refusal controls held; adoption producer/consumer trace is next. No closed group or phase acceptance. |'),
 ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT):** '+private),
 ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | Current architecture and H1-H5 run on8364. Repaired Root/ordinary evidence is retained. Full stack, parent, startup and release acceptance remain open. |'),
],'- ROOT سبب رفض القراءة اتضح: مالك بيانات النواة مختلف عن افتراض الأداة، بينما العملية نفسها بصلاحية Root. نصحح المراقب فقط. فحص حالة المخاطر توقف لاحقًا عند استعادة الطلب؛ مسار التبنّي الفعلي قيد التحقق، والفحصان الآخران مستمران.',cleanup_root_summaries=True)
print('CLAIM_SHA256',sha(f))
