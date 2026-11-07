from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107'
q.mkdir(exist_ok=True)
f=q/'CLAIM.json';assert not f.exists()
claim={
 'status':'ROOT_CLAIMED_NATIVE_OWNER_NAMESPACE_COMPATIBILITY_SOURCE_BEFORE_EDITS',
 'owner':'Root01a187fc / win-naji; one integrated independent review before acceptance',
 'branch':'codex/p6-arm-installed-role-control / existing PR140',
 'worktree':str(R/'.claude/worktrees/p6-arm-installed-role'),
 'preserve':'Original branch04033147, immutable adbd host-reader/frozen contexts, native ordinary19 PASS, original installed INFRA and metadata attempts stay intact. Old run process/namespace retirement remains UNCONFIRMED.',
 'source_files':['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py','NEW tests/unit/scaffold/test_root_namespace_view.py'],
 'development_dependencies':'Ordinary merge exact adbd host-reader union, latest verified PR128 containment source, and current main into existing PR140. Preserve every conflict stage; only HANDOFF conflicts may be resolved routinely. Do not edit the immutable contexts or another owner files. Parent integration is not parent/main acceptance.',
 'effective_plan_inputs':{'SI':'7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d','Linux':'39918b4daaacbcf41361c751b203d5510f044552c6d5f105a37810fe41c552da','finding':'Current product plans require PID/mount isolation and real native process/clock safety; no mandatory CONFIG_TIME_NS feature was found. The old tool assumed the optional proc time interface always exists.'},
 'native_evidence':'V3 raw70b8380e: actual Root0, native procfs, mandatory pid/user/mnt nsfs identities, both time links and timens_offsets genuinely absent, config.gz absent, original five-file census exact. This is not CONFIG-disabled or global-clock proof.',
 'cohesive_goal':'Capture and compare the native namespace view honestly on supported target kernels. Mandatory actual pid/user/mnt identities become device+inode, with native procfs/nsfs and same alive Root PID/birth/boot binding. Time interface is either fully observed (real time/time_for_children identities plus offsets, equality required) or the closed three-path lstat-absent view measured on actual procfs. Partial/permission/change/invalid views refuse; no0/None/fake namespace, caller flag or healthy/global-clock claim.',
 'preserved_guards':['Actual Root0 credentials and positive same-container PID/start/boot; no cross-container fakePID1/adoption.', 'Original process group/session ownership,180-second inherited monotonic timerfd3, descendant/pidfd/reap proof, ECHILD/fence/prefix absence, no-live-owner-stop and exact conditional metadata cleanup.', 'Ordinary protected Root0/0700 ancestry and dev/ino, single-link/closed canonical owner/census/hash/courier/source/artifact evidence. Missing owner still refuses normal cleanup; old run is not adopted or synthesized.', 'Available time identities remain strictly native and equal across bootstrap/candidate/retirement. Explicit unavailable-interface metadata never asserts unsupported configuration, global time or phaseClock acceptance.'],
 'source_shape':'Standalone trusted couriers must remain stdlib-only and capture the same exact observer as candidate validation. Suppress site startup for trusted courier/metadata-only code where its import closure permits. No candidate package import before authenticated owner/fence. No new general command/path/FD/target interface.',
 'tests':'Preserve original assertions/guards. Add meaningful closed view/partial/permission/replacement/malformed and native clock/ownership controls. Ordinary DATA is not Root authority. Freeze literal selectors/reserved names and all source/archive identities. Qualify exact changed Root/Gate tests then target .3 ordinary/one installed purpose only under original runner/review/180 limits.',
 'artifacts':'Requalify actual164wheel inputs and seven artifact bytes after dependency merges. Reuse only when exactly unchanged; never rebuild/retest unchanged GREEN merely for docs/header differences. Input changes require genuine builder qualification, no false rebind.',
 'limits':'No product172.31.0.2 edits/tests, RouterOS action, credentials/signin/paid/LIVE, laptop power or target manual cleanup. This source claim does not release a native role run before qualified source and integrated review.',
 'phase_accepted':False,
}
f.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
state=('The actual V3 metadata receipt is qualified only as observation: mandatory native pid/user/mnt identities exist; both time links, offsets and kernel configuration are absent. The five original artifacts match. '
       'Root now owns the namespace compatibility source goal in existing PR140. The exact lease and safety contract are native-namespace-source-remedy-20261107/CLAIM.json. '
       'The native owner will retain real process and mandatory namespace identity and record either a fully measured time view or a closed measured not-exposed interface. This is not a claim about CONFIG_TIME_NS or global clocks. Partial/error/change still refuses. '
       'All original Root/PID/birth, timerfd180, pidfd/reap/fence/prefix and physical custody guards remain required. Missing old owner metadata is not synthesized. '
       'Next: integrate the preserved host-reader/current dependencies in the existing branch, implement and qualify the observer, then close one integrated review before any native role acceptance. Old process/namespace retirement remains UNCONFIRMED. Full role, IMAGE, startup, gates, main merge and release remain open.')
m.update(R,head,'docs: claim native namespace compatibility without invented identities',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / win-naji; PR140 DRAFT):** '+state),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / win-naji; PR140 DRAFT | Native namespace-view compatibility source claimed. Actual available identities and all lifecycle/physical custody guards stay required. No role or old retirement acceptance. |'),
],'- ROOT بدأ تعديل أداة الفحص لتسجّل إمكانات النواة الموجودة فعلًا، دون اختراع معرّفات للمفقود. حراسة العملية والملفات والمهل باقية، ولا إعادة لدور الخزنة قبل التحقق من المصدر ومراجعته.',cleanup_root_summaries=True)
print('CLAIM_SHA256',hashlib.sha256(f.read_bytes()).hexdigest())
