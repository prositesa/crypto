from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/si8-root-pair-client'
C = R / '.cache/claude-85437152/si8'
statics = json.loads((C / 'ROOT_PAIR_WIP_STATIC_RESULT.json').read_text(encoding='utf-8'))
assert len(statics) == 3 and all(row['exit'] == 0 for row in statics)
mf_proof = json.loads((C / 'ROOT_PAIR_MANIFEST_WIP_PROOF.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W / 'src/trader_safebox/data/MANIFEST.toml').read_bytes()).hexdigest() == mf_proof['sha256']
files = ['deploy/router/safebox_state.py', 'deploy/router/supervisor_image.py', 'src/trader_safebox/approve/pairing.py', 'tests/safebox/approve/test_pairing.py', 'tests/safebox/approve/test_pairing_root_reference.py', 'tests/unit/deploy/test_safebox_pair_client.py']
ledger = W / 'docs/spec/mistakes-ledger.md'
assert not ledger.exists()
# Continue the EXISTING canonical document at its exact logical path; never invent a second ledger.
canonical = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', 'origin/main:docs/spec/mistakes-ledger.md'], cwd=R)
canonical_blob = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'origin/main:docs/spec/mistakes-ledger.md'], cwd=R).decode().strip()
text = canonical.decode('utf-8').replace('\r\n', '\n')
text += '\n\n## SI8 Root preview identity and persistent Root framing (2026-11-10)\n\nThe unfinished IMAGE wrapper routed pair commands to init. Root pair replies use a persistent plain-frame socket; the import helper sends three descriptor rights and waits for EOF, so reusing it would misclassify a committed decision. The new closed client reads one original frame, authenticates the same role/daemon across the public y/n preview and sends the retained request_id conditionally; code expiry/reuse cannot redirect that decision. The internal reference, cookies, tokens and raw frames are never terminal output. New SQLite controls include fresh time under BEGIN IMMEDIATE, exact expiry/reuse, one concurrent winner and lost observer response. SOURCE WIP: six-file statics GREEN, 86 client and 11 server runtime cases UNRUN; no native Root admission, device approval, image/deploy or full-phase acceptance. Earlier style/type and quoted inline proof preparation failures are retained; one WIP recorder stopped before commit on missing legacy-branch ledger. Restored the EXISTING canonical ledger from recorded Git blob at the SAME logical path, not a new memory/ledger. No oracle, product deadline or source authenticity guard was relaxed.\n'
ledger.write_text(text, encoding='utf-8', newline='\n')
prep = {'failure': 'WIP recorder FileNotFoundError on legacy2ab missing docs/spec/mistakes-ledger.md; stopped before readiness/commit', 'restored_logical_path': 'docs/spec/mistakes-ledger.md', 'canonical_git_blob': canonical_blob, 'canonical_raw_sha256': hashlib.sha256(canonical).hexdigest(), 'manifest_checkpoint_reused': mf_proof['sha256'], 'current_static6_green_preserved': True}
(C / 'ROOT_PAIR_WIP_PREP_DOC_RECOVERY.json').write_text(json.dumps(prep, indent=2) + '\n', encoding='utf-8', newline='\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON: SI8 currentSOURCE_WIP authored on SAMEclaude/p5-si8-compose/base2ab: Root closedIMAGE pair dispatch+plainnoFD/persistentoneframe client, originalRoot/role/source/daemon custody, publicpreview/y-n andconditionalexistingrequest_id/no retry/privateoutput; UID realSQL conditionalRoot branch+11newcases, E11 realsocket+MODELedCLI86newcases. All6currentfiles Ruff/format/Mypy GREEN; old55statefunctions exact, old130IMAGE except2line_wrapperdispatch inverseexact; Kernel8aa667 UNCHANGED. MF ONLY2actualSHA rows+newtestmember, allotherfields/rules exact. All97newruntimecases UNRUN, nativeActor/image/merge/deploy/device/SMTP/LIVE/fullphase notaccepted. WIPrecorder missinglegacyledger STOPPEDbeforecommit; EXISTING canonicalledger restored fromGit{canonical_blob[:12]} atSAMElogicalpath, no parallelstore. Next currentPG+new97/affectedlegacychecks/frozenintegratedreview/nativegovernedproof/actualIMAGE. Parent Source0KIT2adc/b5c retained; currentP6 A/B7136P1skip14testF each plusstepexit (15findings), ownerUIDfixture/scoped2FD_HEADROOMmeasurement next; no source/operatoracceptance. Full5/6OPEN.\n'
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
rows = s.splitlines(keepends=True)
hits = [i for i, row in enumerate(rows) if row.startswith('| P5 SI8 safe-box page composition |')]
assert len(hits) == 1
rows[hits[0]] = '| P5 SI8 safe-box page composition | Root01a187fc client / UID SQL / E11 clienttests / win-naji | CurrentSOURCE_WIP RootpairCLI+conditionalexistingrequest_id authored;6fileRuff/format/MypyGREEN;11server+86client runtimeUNRUN. MF2hashes+1newmember only; Kernelunchanged. Legacycanonicalledger restoredexactlogicalpath afterSTOPbeforecommit. CurrentPG/new97+affectedlegacy/nativeActor/image/review/release/fullSI8 OPEN; laterkeys/account/limits/mail/DEVICE_PAIRED untouched. No device/router/LIVE act. |\n'
s = ''.join(rows)
summary = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert s.count(summary) == 1
s = s.replace(summary, summary + '- كوديكس وفريقه كتبوا عميل اقتران Root وربط الموافقة بنفس الطلب المعروض؛ الفحوص الساكنة للملفات الستة ناجحة، و٩٧ حالة جديدة لم تُشغّل بعد. لا قبول تشغيلي أو نشر أو إغلاق مرحلة.\n\n', 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
paths = [*files, 'src/trader_safebox/data/MANIFEST.toml', 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md']
for args in (['diff', '--check'], ['add', '--', *paths], ['commit', '-m', 'WIP: bind trusted Root pairing client decisions to the previewed request'], ['push', 'origin', 'claude/p5-si8-compose']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
record = {'head': head, 'worktree': str(W), 'status': 'SOURCE_WIP_STATIC6_GREEN_RUNTIME97_UNRUN', 'source_hashes': {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in files}, 'manifest_proof': mf_proof, 'doc_recovery': prep}
(C / 'ROOT_PAIR_CLIENT_SOURCE_WIP.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print('SI8_SOURCE_WIP_SAVED', head)
