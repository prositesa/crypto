from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).resolve().parent
r=Q/'ROOT_IMAGE_POLICY_INTEGRATED_SOURCE_REVIEW.json'
assert hashlib.sha256(r.read_bytes()).hexdigest()=='f44f0d1032568e9b15f947190e412461c559d6cde4b7be91e8a7b44214a67083'
p=ROOT/'.cache/p6-full-closure/native-import-proc-view-20261107/INDEPENDENT_INTEGRATED_SOURCE_AND_DATA_REVIEW_E11.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='9ee6c76d446e2dfc095894073ffbb4be953552c47862d52119470bf6a478d088'
image=(
 'Root independently reviewed the whole current IMAGE transport policy component and its whole test file on c2d82f538, CLOSED with zero findings, receipt f44f0d1032568e9b15f947190e412461c559d6cde4b7be91e8a7b44214a67083. '
 'The genuine own native Root/LIVE vps Role establishes provenance; the exact closed eight-field body supplies transport DATA only, never PID/readiness/slot/consent/GO-LIVE authority. '
 'Fixed directory Root0:1001 mode0750, policy0440 and held Root-only lock0600, anchored nofollow custody, original single-link regular-file guards, atomic fsync publication, conditional owned retirement and all-descriptor close are reviewed. '
 'The concrete first-boot directory nlink bug is repaired using stable directory dev/ino/mode/UID/GID only; regular file nlink remains strict. '
 'Only original run_services changes: publish before ONE original normal Core constructor and keep original SSH maintenance on policy failure, then retire after supervisor lifetime. Other original named functions and old13/native-helper ASTs are exact. '
 'Actual old13 DATA PASS/raw e64eb00d remains bounded; E11 runs only new10 causal controls, not the old13 again. Source review is separate from these pending results. '
 'Evidence: .cache/p6-full-closure/native-image-channel-profile-20261107/ROOT_IMAGE_POLICY_INTEGRATED_SOURCE_REVIEW.json. '
 'Next: terminal new10, original governed native policy proof, integrate genuine UID consumer and startup, qualify current dependencies/full gates, verified merges and required image/release/deploy. No native helper execution or full PR/phase acceptance is released by this review.'
)
proc=(
 'E11 closed ONE independent whole two-file source and DATA26 batch review with zero findings, receipt 9ee6c76d446e2dfc095894073ffbb4be953552c47862d52119470bf6a478d088. '
 'Current docs-only 2a882ebfe retains exact product1413 and fixture25d3. Only public proc boot metadata observation changed; original private Root/1010/PID/birth/namespace/peer checks and other named nodes remain strict. '
 'Actual strict26 DATA PASS/raw b8f976067c76b038aa900f3ef995af0e9168203b1da32a6e9945ae562ab20e97 held all source/index/physical files/ZIP/image and own Docker retirement. '
 'Original13 PASS/14 FAIL/raw63048 remains RED; incomplete lstat fixture port caused early mismatch and vacuous negative passes. The fixture-only remedy preserves all old payload/assert ASTs and adds reached-boundary controls. '
 'The earlier real native public1 remains separate and is not replayed on x86; no fresh27 or Root import claim. '
 'Evidence: .cache/p6-full-closure/native-import-proc-view-20261107/INDEPENDENT_INTEGRATED_SOURCE_AND_DATA_REVIEW_E11.json and DATA26_RESULT.json. '
 'E11 prepares current-head official ARM affected27 because the real public1 is not yet run on ARM; Root will verify exact source/projection/caller and invoke once. '
 'Original PR142 4b4 whole gate remains immutable and separate; integrate this same SI9 successor afterward, no new PR/memory. '
 'Actual import/init/pins/genesis/STATE/normal startup, required current gates, verified merges, image/release/deploy and full5/6 acceptance remain open.'
)
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
record.update(ROOT,head,'docs: close independent policy and proc-view component reviews with exact remaining checks',[
 ('- **P6 actual sbox role bootstrap CURRENT','- **P6 actual sbox role bootstrap CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR131 DRAFT):** '+image),
 ('| P6 actual sbox role bootstrap |','| P6 actual sbox role bootstrap | E11 author / Root01a187fc reviewer / win-naji; PR131 DRAFT | '+image+' |'),
 ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc-view author / E11 reviewer / win-naji; PR142 DRAFT):** '+proc),
 ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc-view author / E11 reviewer / win-naji; PR142 DRAFT | '+proc+' |')],
 '- ROOT أُغلقت مراجعتان مستقلتان بلا ملاحظات: سياسة اتصال Core بالخزنة، وتصحيح قراءة بيانات النظام. التالي فحوص الحالات الجديدة وفحص عميل الخزنة على الراوتر؛ إصلاح حصر العمليات مستمر، ولا إغلاق نهائي بعد.',True)
