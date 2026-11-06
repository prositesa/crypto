from pathlib import Path
import hashlib
import json
import importlib.util
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(q/'SOURCE_READY.json')=='1f608f8d3d1e27660b70833a3c59df910710233147e686849484fc92ce5b2c2a'
assert sha(q/'probe_native.py')=='fa7cea280481ae0ed2d27a36c5475ad4e622f0dcd3a47cd4b0a47ad4056c9835'
assert sha(q/'run_probe_once.py')=='bf8a290696863515dc95c020e6c4d3082a59cbaf5d45af6d64cc79cf5540e22e'
review={
 'status':'ROOT_INDEPENDENT_FIXED_READ_ONLY_SOURCE_REVIEW_CLOSED0',
 'reviewer':'Root01a187fc independent of UID author',
 'ready_sha256':sha(q/'SOURCE_READY.json'),
 'probe_sha256':sha(q/'probe_native.py'),
 'caller_sha256':sha(q/'run_probe_once.py'),
 'reviewed':['Entire native observer and caller source, original mkrun/staging encoding and upload mapping, actual saved five local artifact sizes/hashes and original dev/ino',
 'Fixed .3 Root check_target before/after; original committed adbd RouterLink/WindowsSSH/_router_process captured by exact hash and executed in fresh ModuleType with stdlib import guard/restoration',
 'Target only -I -B -S stdlib metadata reads; no fork/exec/subprocess/network/project/candidate imports or writes/uploads/cleanup/signals inside observer',
 'Actual Root0/positive own PID/stat birth/boot, procfs+nsfs fstatfs, fixed namespace magic-link identity and optional availability before-after; absent/partial/permission errors are not capability approval',
 'Bounded config.gz read/decompression, only whitelisted TIME_NS enum/digests emitted; no config/credential/environment/cmdline/all-PID data escape',
 'Unknown run names refused before member open; five expected regular Root0 single-link exact size/hash, held-FD/name identities and private run ancestry/devino before-after; all independent closes required',
 'Host closed typed/canonical receipt, no duplicate keys/bool integer/foreign files/claimed capability or retirement, bounded reply; fixed one local exclusive attempt and original120s, no automatic retry',
 'Original CLAIM remote filename correction explicitly acknowledged: remote snapshot.tar.gz from local router-pack.tar.gz; canonical original staging bytes retained, no producer or safety contract alteration'],
 'controls_reused':'Author21 pure public DATA parser/negative groups and static Ruff/format results, not rerun and not target acceptance',
 'findings_remaining':[],
 'limits':['Native observation only; read access may update access metadata. No explicit target mutation or program test.', 'Original120s transport timeout is not a native hardwall/reap guarantee. Unknown/interrupted attempt remains unknown; no retry or retirement claim.', 'Observed config is evidence, not an independent time capability decision. Source remedy still needs supported native admission proof.', 'Old process/namespace retirement UNCONFIRMED; this probe cannot authorize artifact cleanup or signal/adopt owner.'],
 'phase_accepted':False,
}
f=q/'INDEPENDENT_FIXED_METADATA_REVIEW_ROOT.json'
assert not f.exists();f.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
release={
 'status':'ROOT_RELEASED_EXACT_ONE_READ_ONLY_NATIVE_METADATA_OBSERVATION',
 'owner':'Root01a187fc executes reviewed UID-authored fixed caller once',
 'review_sha256':sha(f), 'ready_sha256':sha(q/'SOURCE_READY.json'),
 'probe_sha256':sha(q/'probe_native.py'),'caller_sha256':sha(q/'run_probe_once.py'),
 'allowed_attempts':1,'target':'original trader-test/root@172.31.0.3 only; original RouterLink/check_target; native Python3.14.8 -I -B -S',
 'scope':'Fixed self kernel feature/config availability plus original protected five-file staging/upload held-FD census. Never a role/gate/product test.',
 'forbidden':'No new args/options, target uploads/writes/removal/reset/PID adoption/signals/process scan/credential or product reads/RouterOS/LIVE/paid/signin/laptop power. No automatic retry after uncertainty.',
 'next':'Execute exact original caller once; preserve raw/receipt/nonzero and record actual metadata limitations in current Now/row/summary samecommit. Formulate source remedy only from observations.',
 'process_retirement':'UNCONFIRMED','namespace_retirement':'UNCONFIRMED','phase_accepted':False,
}
f=q/'ROOT_ONE_FIXED_METADATA_RELEASE.json'
assert not f.exists();f.write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py'); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
expected=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
state=('Ordinary adbd ARM19 PASS retained; installed attempt remains INFRA/raw06109782 and original process/namespace retirement UNCONFIRMED. '
       'Source/kernel audits fdf4ef5a/dab00ebd do not infer disabled TIME_NS from absence or turn early source ordering into native reap proof. '
       'Fixed read-only metadata observer READY1f608f8d is now independent Root source CLOSED0; probe fa7cea28/callerbf8a2906. Corrected remote snapshot.tar.gz mapping and canonical original staging bytes are pinned. '
       'Root releases exactlyONE .3 metadata attempt through original adbd RouterLink/check_target/WindowsSSH/native -I-B-S. Only fixed self proc/ns/config enum-digests and original protected dev27/ino23073093 five-file held-FD census; bounded/read-only/no arbitraryargs/candidate code/cleanup/signals/credential/product/RouterOS/power actions. '
       'Absent/partial/config UNKNOWN never approves capability; original120s is not hardwall/reap. All phase/role/retirement acceptance staysfalse. '
       'After actual receipt, Root proposes smallest supported-kernel source remedy; no Role rerun until fresh qualified source. Frozen contexts/artifact bytes unchanged; full IMAGE/init/slot/startup/gates/merge/deploy/full6 open.')
private=('Actual repaired Root2 unknown-workPASS e4255c74 and completePASS75818881 on d907 retained; borrowerPASS1db79d2b and ordinary55 plus failed5-only5PASS remain qualified on their original measured inputs, no replay. '
         'Actual ordinary current-main81a integration a629 and latest containment parentPR1287d2 integration df735a11c are pushed/verified; only HANDOFF conflicts, saved stages, auto-merged functional-wait tests preserve allassertAST. '
         'Own12 blobs remain exactd907; latest128 two source/test blobs exactly match verified parent. Actual inherited current342file stack is explicit; parent48/106/125/128/129/131/135 acceptance not inferred. '
         'E11 freezes affected architecture and current H1-H5 input checks before native launch; no new terminal check result yet. Wholegate/main merge/release/ARM/import/init/pins/state/slot/startup/deploy/full5/6 remain open.')
m.update(R,expected,'docs: release one reviewed native metadata observation',[ 
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc execution/review / UID author / win-naji; PR140 DRAFT):** '+state),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / UID metadata author / win-naji; PR140 DRAFT | '+state+' |'),
 ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT):** '+private),
 ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | '+private+' |'),
],'- ROOT أداة القراءة المحددة اجتازت مراجعة المصدر؛ أُطلق لها قياس واحد لإمكانات نواة حاوية الفحص وآثار التجهيز الأصلية فقط. فحص الدور المتعثر باقٍ غير مقبول، وتصحيح حالة المخاطر وتجهيز فحوص ربط الخزنة مستمران.',cleanup_root_summaries=True)
print('REVIEW_SHA256',sha(q/'INDEPENDENT_FIXED_METADATA_REVIEW_ROOT.json'))
print('RELEASE_SHA256',sha(q/'ROOT_ONE_FIXED_METADATA_RELEASE.json'))
