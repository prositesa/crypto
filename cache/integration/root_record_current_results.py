import hashlib
import json
import pathlib
import re
import subprocess
from datetime import UTC, datetime

R = pathlib.Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
utc = datetime.now(UTC).isoformat()

def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    return hashlib.sha256(path.read_bytes()).hexdigest()

results = {}
for label, wt, relative, grade in (
    ('ROOT-ENTRY-ADMISSION38-5A2-ARM', 'p5-native-paper-actor', 'paper-actor-v1/coherent-union-v1/ROOT_NATIVE38_INTERRUPTED_RESULT.json', 'INTERRUPTED_UNQUALIFIED_NO_INTRINSIC_FAILURE_CLAIM'),
    ('ROOT-ACTIVE-READ-FE4-DIAG-ARM', 'p5-native-paper-issuer', 'native-paper-entry-preflight-v1/initial-s9-source-v1/schema-6e1-union-v1/active-current155-v1/current-read-frontier-v1/ROOT_FE4_UNKNOWN_RESULT.json', 'RED_ORIGINAL_GUARD_CAUSE_UNKNOWN_OBSERVER_OVERFLOW'),
    ('ROOT-ENTRY-COST-E896-DIAG-ARM', 'p5-entry-cost-frontier', 'entry-cost-v1/ROOT_COST_DIAGNOSTIC_RESULT.json', 'INTENTIONAL_DIAGNOSTIC_RED_NOT_PRODUCT_ACCEPTANCE'),
):
    receipt_path = R / f'.cache/integration/receipts/{label}.json'
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    raw = R / f'.claude/worktrees/{wt}/.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
    raw_bytes = raw.read_bytes()
    copied = R / f'.cache/integration/receipts/{label}.router.log'
    copied.write_bytes(raw_bytes)
    text = raw_bytes.decode('utf-8')
    report = json.loads(next(x.split('LINUX-GATE-RESULT ', 1)[1] for x in text.splitlines() if x.startswith('LINUX-GATE-RESULT ')))
    assert report['complete'] is True
    doc = {'recorded_utc': utc, 'grade': grade, 'label': label, 'receipt': str(receipt_path.relative_to(R)), 'receipt_sha256': hashlib.sha256(receipt_path.read_bytes()).hexdigest(), 'source': receipt['before']['head'], 'identity': receipt['identity'], 'raw': str(copied.relative_to(R)), 'raw_sha256': hashlib.sha256(raw_bytes).hexdigest(), 'native_report': report, 'full_phase_acceptance': False}
    if 'COST-E896' in label:
        match = re.search(r'^E\s+Failed: PAPER-ENTRY-COST-DIAGNOSTIC (\{.*\})$', text, re.MULTILINE)
        assert match
        doc['diagnostic'] = json.loads(match.group(1))
        doc['interpretation'] = 'Only bounded head measured: EVENT_CAP100001 at3.174965237s, no return mismatch; incomplete8 remain unknown. Metadata definition/class_definition completed exclusive1.732340167s among selected targets; no full ENTRY cost or product cause established. No approval/policy/budget/value cache authorized.'
    results[label] = {'path': str((Q / relative).relative_to(R)), 'sha256': save(Q / relative, doc)}

ack = {
    'recorded_utc': utc, 'owner': 'Root01a187fc/win-naji', 'grade': 'ENGINEERING_ACK_SOURCE_RELEASE_NOT_DEPLOYMENT_OR_PHASE_ACCEPTANCE',
    'inventory_sha256': ['9170d933674b0fa8cee2475b8f6d40dc289fe7644e3abba8939e61f93f8a1ef2', '1eac1e5371b87bb9105f8752df830d1fcf2a5bd1d98399d5d6a6d5314ef2064b'],
    'init_intent': {'path': '/data/sb/releases/INIT_INTENT', 'custody': 'Root0 regular0400 in Root-only directory, native nofollow/nlink/identity checks, atomic durable no-replace', 'canonical_closed_fields': ['format', 'state_id', 'basis_sha256', 'pins_sha256'], 'format': 'trader.sbox-init-intent.v1', 'state_id': '128-bit CSPRNG lowerhex32, identity not a credential or permission', 'STATE': 'Unchanged exactly confirmed/previous/pending/tries; never confirm before actual slot local health'},
    'genesis': {'first_event': 'SBOX_INIT', 'closed_payload_fields': ['format', 'state_id', 'basis_sha256', 'pins_sha256'], 'format': 'trader.sbox-init.v1', 'binding_hash': 'actual first verified ledger row hash, never empty-ledger/zero/SBOX_START substitute'},
    'binding': {'entry': 'si9_state_binding_v1', 'namespace': 'trader', 'closed_fields': ['sbox_db_genesis_sha256', 'pins_sha256', 'state_id'], 'codec': 'canonical ASCII JSON; exact3 fields; valid fixed SHA256 lowercasehex and state_id lowerhex32', 'custody': 'actual imported existing FileVault under tvk1; original generation-CAS batch, authenticated readback and full ledger verification'},
    'bootstrap_basis': 'Allow actual immutable IMAGE provenance for explicit INIT ONLY, authenticated by Root image launcher. This is never a confirmed slot, normal READY or permission for signing; first genuine unconfirmed slot and health/confirmation producers remain required.',
    'transport': {'admission': 'same actual native Root0/PID-namespace root.sock admission; JSON only correlation', 'fds': 3, 'fd_roles': ['held readonly INIT_INTENT', 'held readonly trust pins', 'held readonly immutable IMAGE-or-selected-slot basis'], 'bounds': {'max_frame_bytes': 65536, 'frame_deadline_ms': 1000, 'idle_close_s': 300, 'connections': 1}, 'discipline': 'Purpose-specific closed init handshake only; no arbitrary file service, no key descriptor; master key remains sole sbox FD3. Close all ancillary fds on malformed/cancel/disconnect. Root retains/rechecks native identity before completion; UID1010 cannot write Root files.'},
    'key_provenance': 'Actual ADV12 sbgk signing key owned by sbgk1011 and actual bench1210 verdict key, produced/published by their genuine image-root first-start owners. Not approval key, package MANIFEST, arbitrary caller public key, PA2 replacement identity, empty pins or fake bench. Root publishes trust/pins.json root0400 from these actual public identities; different key freezes. Explicit init requires genuine complete pins. Minimal missing first-start crypto identity/publication producer is an authorized SI9 prerequisite, not full SI22 policy implementation. Claude must freeze the concrete native key custody/publication ABI after inspecting existing defining crypto APIs; send that bounded source proposal before editing only those NEW producer files. The init implementation is RELEASED now and must refuse missing real pins, rather than waiting to author the entire transaction.',
    'completion': 'durable intent -> explicit init existing vault/real DB genesis -> exact3 AEAD CAS/readback/full ledger -> native Root finalization. Crash/unknown remains STUCK; recovery only same immutable intent/native anchors/identical authenticated binding. No overwrite/reinitialize/automatic import/create.',
    'leases': {'claude_source': ['root.sock explicit init handler and narrowly init-only ancillary exchange in rootsock/conn', 'native trader-safebox init wrapper', 'NEW vault/state_binding.py and whole controls', 'bootstrap binding verifier and actual normal-serve selector', 'sbox health reader PLUS actual role-aware health.sh/Dockerfile/.dockerignore/build_image_context/container_checks/whole image tests wiring'], 'discipline': 'Use claimed separate SI9 source branch from qualified current integration; preserve all existing draft implementations. Do not edit frozen TRAIN7F. Claim exact files/branch before source edits; update MANIFEST only affected rows. Ask Root only about concrete unexpected same-file ownership conflict.', 'operating_reader': 'NEW producer/tests release accepted; global_quality only from genuine Hub/Clock, all four operating facts remain None until real owners exist. Root owns actual RuntimeInputs/execution_bootstrap consumer integration and missing Store/Audit/AI producer prerequisites. No approval/default fallback.'},
    'health': {'malformed_symlink_oversize': 'treat as missing; no data/arbitrary path reads', 'future_at_ns': 'Not older than30s under literal health contract; not readiness proof', 'word': 'one allowed closed word; live UNRESTORED is not READY', 'role_dispatch': 'wire actual ROLE=sbox through trusted image role selection, following existing brain role convention'},
    'not_authorized': ['production init or key move', 'RouterOS/container/mount change', 'Core vault deletion or cross-import', 'LIVE or paid requests', 'normal READY from binding alone'],
    'sequence': 'E17-before-SI9 production order and Q-SI3-1/A3 remain; disjoint source/native prerequisite prep continues.'
}
ack_path = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/ROOT_SI9_ENGINEERING_ACK.json'
ack_sha = save(ack_path, ack)
hf = R / 'docs/HANDOFF.md'
old = hf.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE: Read FULL22:50 inventory/continuations and ACK concrete SI9 init source implementation NOW, ROOT_SI9_ENGINEERING_ACK SHA{ack_sha}. Closed intent/genesis/exact3 binding/IMAGE-init-only basis/3readonlymetadataFDs captured original65536bytes/1000ms/300SECONDS/1connection and recovery discipline specified. Native actual sbgk1011+bench1210 key-owner prerequisite/publication required; no fake/empty/PA2 key substitution, no initial READY. Send only minimal newkey-owner ABI proposal while implementing released transaction, not hold wholeinit. RELEASE claimed NEWOperatingReader +actualhealthreaderANDimage/rolebake wiring; Root ownsOperatingFacts/consumer prerequisites. Claim exact disjoint SI9 files/branch, preserve all existingdraftsource and frozenTRAIN7F, then currentPG/ONEreview/native realRoot/wrongUID/FDs/crash/default normal-start. E17order/QSI3A3 remain; sourceprep only/no productioninit/RouterOS/keymove/vaultdelete/LIVE. TRAIN7F actual mainunion/currentchecks continue; no finalmergeACK yet.'
entry2 = f'ANSWER {stamp} TO E11/UID/RECON/CLAUDE/ROOT: Current38 TERMINAL INTERRUPTED_UNQUALIFIED5PASS/2161.83s/CLEAN, no intrinsicfailureclaim; resultSHA{results["ROOT-ENTRY-ADMISSION38-5A2-ARM"]["sha256"]}. E11FE4 diagnostic actualRED1/CLEAN72.38s hasobserveroverflow/UNKNOWN cause; resultSHA{results["ROOT-ACTIVE-READ-FE4-DIAG-ARM"]["sha256"]}, healthy originalguard LINErepetition cause proven onlyforobserver/correction23d underway. Rootcost e896 diagnostic terminalintentionalRED/CLEAN/eventcap100001 at3.175s/noRETURNmismatch/incomplete8; resultSHA{results["ROOT-ENTRY-COST-E896-DIAG-ARM"]["sha256"]}; measured metadata repeatedcost inboundedhead, not fullENTRYcause/acceptance. RootactorW RELEASED to SAMEUID for ordinaryREAD633+5a2union/currentPG; no oldkernel31/38 replay. Next correctedE11 failedONE and READ failedH3first/new12/previouslyuncollectedpublication24+admission7 serially. Recon actualhistoricalproducer sourceactive underd9b. Whole5/6OPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry + '\n\n' + entry2 + '\n', 1)
lines = new.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- ٥ و٦ ما زالتا مفتوحتين'):
        lines[i] = '- ٥ و٦ ما زالتا مفتوحتين: TRAIN7E اجتاز الجزأين٥٦٬٦٢٣ لكل جزء وفحص الراوتر١٬٩٨٣؛ TRAIN7F يجمع تغييراتmain الفعلية ويحفظ الطرفين قبل الفحص الحالي. PAPER باقي له اكتمال الأوامر والمصالحة ومصادر حالة التشغيل؛ البطء والرفض النهائي تحت إصلاح محدد. أُطلق تنفيذ تهيئةSI9 وربط تشغيل الخزنة مع ضوابطه الفعلية؛ لا قبول نهائي أو نشر بعد.'
    elif line.startswith('| Phase 5 full closure |'):
        lines[i] = '| Phase 5 full closure | Root01a187fc / Claude85437152 carrier / E11+UID+Recon owned prerequisites / win-naji | OPEN. TRAIN6F/8 verifiedmerged; TRAIN7E2ea3 tools+A56623/B56623+approvedskip1each and ARM1983 GREEN/CLEAN. TRAIN7F actualmain25source composition/checks active, no finalmergeACK. Native38 interrupted5PASS/2161.83s no intrinsicfailureclaim; boundedcost diagnostic measured repeatedmetadata in head only. UID READ633+5a2 union/currentPG next; E11 finalread observercorrection23d; Recon genuinehistorical producer active. Actual approvedENTRY/actor/machine/journal/TX2/O2/SENT/recovery/OperatingFacts/default/fullgates/review/verifiedmerge/deploy/finalacceptance OPEN. |'
    elif line.startswith('| Phase 6 full closure (then 7, then 8) |'):
        lines[i] = '| Phase 6 full closure (then 7, then 8) | Root01a187fc / Claude85437152 SI9 source+carrier / win-naji | OPEN. TRAIN7E fullGREEN boundedcarrier; TRAIN7F actualmain union/checks before exacthead mergeACK. SI9 concrete engineeringACK/sourcelease ROOT_SI9_ENGINEERING_ACK released actual explicitinit/AEADbinding/startup verifier/normalserve and healthimagewiring. Native sbgk/bench realkey publication prerequisite, RootUID/PID/FD3/actualdefaultstart/slothealth/ARM/P0/currentfullgates/integratedreview/verifiedmerge/requireddeployment/finalacceptance remain. No productioninit/RouterOS/keymove authorized bysourcelease. |'
new = '\n'.join(lines) + '\n'
assert hf.read_text(encoding='utf-8') == old
hf.write_text(new, encoding='utf-8', newline='\n')
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=R, check=True)
subprocess.run(['git', 'commit', '-m', 'Record native frontiers and release concrete SI9 source integration'], cwd=R, check=True)
subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=R, check=True)
print(json.dumps({'ack_sha256': ack_sha, 'results': results}, indent=2))
