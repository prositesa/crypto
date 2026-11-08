from datetime import UTC, datetime
from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
head = 'b2d8e0bb5e6dafebdaacfe31cecbd3b26fbb7263'
label = 'ROOT136-ARCH-b2d8'
gh = 'C:/Program Files/GitHub CLI/gh.exe'


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(w), *args], encoding='utf-8').strip()


assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
rp = r / '.cache/integration/receipts' / f'{label}.json'
receipt = json.loads(rp.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == receipt['after']['head'] == head
raw = w / '.cache/linux-gate' / label / 'run-0001/pytest-A.log'
text = raw.read_text(encoding='utf-8')
rows = [line.removeprefix('LINUX-GATE-RESULT ') for line in text.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(rows) == 1
result = json.loads(rows[0])
report = result['steps']['pytest-A']['report']
counts = report['outcomes']
busy = subprocess.check_output(['docker', 'ps', '--all', '--filter', f'label=trader.linux-gate.label={label}', '--format', '{{.ID}} {{.Names}}'], encoding='utf-8').strip()
assert not busy
pg_path = q / 'PG_UNION_b2d8_RECEIPT.json'
pg = json.loads(pg_path.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
packet = {'status': 'GREEN_BOUNDED_ARCHITECTURE' if receipt['exit'] == 0 else 'RED_ARCHITECTURE_PRESERVED_NOT_READY', 'head': head, 'label': label, 'native': {'machine': result['machine'], 'python': result['python'], 'outcomes': counts, 'deselected': report['deselected'], 'skips': report['skips'], 'failures': report['failures'], 'own_label_cid': 0}, 'receipt': {'path': str(rp), 'sha256': hashlib.sha256(rp.read_bytes()).hexdigest(), 'identity': receipt['identity']}, 'raw': {'path': str(raw), 'sha256': hashlib.sha256(raw.read_bytes()).hexdigest()}, 'pregate': {'path': str(pg_path), 'sha256': hashlib.sha256(pg_path.read_bytes()).hexdigest(), 'static_only': True, 'affected_paths': 188, 'printed_scope': pg['printed_affected_command']}, 'reuse': 'Exact476blob40closure+21closedsourcepins/a2otherbytes; Root-qualified385 is382oldPASS+failed3PASS composition. Original73PASS/5FAILRED, prior4PASS and40PASS preserved separately. No385/73/40 replay.', 'remaining': 'Full188 all-owner/currentauthoritative/nativeARM/default500STOP/physicalCLI terminal/newbuild/deploy/wholephase/verifiedmainmerge remain OPEN; no mergeACK.'}
terminal_path = q / 'TERMINAL_ARCHITECTURE_E11.json'
terminal_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
if receipt['exit']:
    print(json.dumps(packet, ensure_ascii=False, indent=2))
    raise SystemExit('Architecture RED preserved; attribute actual findings before any fix/readiness.')
assert counts.get('passed', 0) > 0 and counts.get('failed', 0) == 0
passed, skipped = counts['passed'], counts.get('skipped', 0)
status = (f'Ordinary reviewed142dependency delivered on SAME136 executedb2d8e0bb5 afterclaimc1dc/canonical4949; supplier142result597c productc7 reviewed/40PASS exact. CURRENTstaticPG_UNION_b2d8 GREEN188/tool+plans+sourceinputidentityheld; official {label} GREEN {passed}PASS/0FAIL/{skipped}SKIP/{report["deselected"]}DESELECT, cleanbeforeafter/CID0. This is actualarchitecture only, notfull188native/fullgate/ARM/phaseacceptance. EXACT2468pathsa2; 6supplierproduct/testfiles exact597c, ALLothernonmetadata exacta2,40import/package/fixtureclosure476blobs allsameexecutedsupplier, all21closedSOURCE_FILES/builders/deployoracles exacta2; proof216ce8. Reuse385 ONLYRootqualified382oldPASS+failed3PASS composition; original73PASS/5FAIL remainsRED,4PASS+40PASS source-qualified separately, no blanketreplay/sum. OnlyAGENTS/HF conflicts resolved withall3stages archived/canonical60/61/62+old3fixturelessons retainedunnumbered; no productconflict/newfeature/performancefix. H1-H5 source/input/callee8f8bc retained, no1325nativeclaim. Rootmaystage/rebuildcurrenttrain afterexactheads/currentqualification; full188authoritative+ARM/default500STOP/newbuild/deploy/physicalCLIterminal/whole5_6/mergeACK OPEN. NormalSync41106LOCK_HELD retained/nooverride/duplicate; Rootcanonicalmirror owns.')
p = w / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines(keepends=True)
output = []
replaced = [0, 0]
for line in lines:
    if line.startswith('- **TRAIN7 PR136 reviewed142 dependency integration CURRENT:**'):
        output.append('- **TRAIN7 PR136 reviewed142 dependency integration CURRENT:** ' + status + '\n')
        replaced[0] += 1
    elif line.startswith('| TRAIN7 PR136 container context union repair |'):
        output.append('| TRAIN7 PR136 container context union repair | Root/E11 /root/e11_takeover / win-naji / SAME136 | ' + status + ' |\n')
        replaced[1] += 1
    elif line.startswith('- E11:'):
        output.append(f'- E11: دمج إصلاح تسجيل الخروج في ١٣٦ اكتمل، وفحص المعمارية نجح في {passed} حالة. نتيجة الـ٤٠ اختبارًا محفوظة بمدخلات مطابقة؛ بقية القبول الكامل وARM وإخفاقSTOP الأصلي والنشر باقية.\n')
    else:
        output.append(line)
assert replaced == [1, 1]
p.write_text(''.join(output), encoding='utf-8', newline='')
subprocess.run(['git', '-C', str(w), 'add', '--', 'docs/HANDOFF.md'], check=True)
subprocess.run(['git', '-C', str(w), 'commit', '-m', 'docs: record image dependency architecture qualification'], check=True)
carrier = git('rev-parse', 'HEAD')
assert git('diff', '--name-only', head, carrier) == 'docs/HANDOFF.md'
assert not git('status', '--porcelain')
qual = {'status': 'DOC_ONLY_CARRIER_ALL_EXECUTED_PRODUCT_TEST_AGENTS_BYTES_EXACT', 'executed': head, 'carrier': carrier, 'changed_paths': ['docs/HANDOFF.md'], 'native_terminal_packet_sha256': hashlib.sha256(terminal_path.read_bytes()).hexdigest(), 'actual_native_outcomes': counts, 'PG_static_affected188': True, 'new_full_native_gate_or_ARM_phase_acceptance': False}
qp = q / 'ARCHITECTURE_RESULT_DOC_CARRIER_QUALIFICATION_E11.json'
qp.write_text(json.dumps(qual, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(w), 'push', 'origin', 'HEAD:refs/heads/codex/p6-image-input-identity'], check=True)
before = json.loads(subprocess.check_output([gh, 'pr', 'view', '136', '--repo', 'prositesa/crypto', '--json', 'body,title,headRefOid,isDraft'], encoding='utf-8'))
(q / 'PR136_BODY_BEFORE_ARCHITECTURE_RESULT.json').write_text(json.dumps(before, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
assert before['headRefOid'] == carrier and before['isDraft'] is True
body = f'''IMAGE validation binds the actual captured Git source to the existing context producer and exact Docker COPY census, including SafeBox artifacts. The current V2 source census includes all 21 closed router inputs; historical V1 receipts retain their original 13-input scope. The tracked bootstrap example preserves the installed runtime path and bytes, while strict source, wheel, context and COPY checks remain in place.

This branch now ordinarily includes reviewed PR142 account-operation repairs. Validate the genuine HUMAN journal tip and retain INTENT before local STATUS cleanup; register the new pending operation after previous operations retire. Cleanup failure retains UNKNOWN without RUN. This introduces no physical sign-out/removal completion claim or new authority.

Current qualification:
- Executed source `{head}`: default pregate GREEN static, **188 affected paths** printed with exact tool/plan/source identity. The complete affected native scope remains required before a full gate.
- Official `{label}`: **{passed} passed, 0 failed, {skipped} skipped, {report['deselected']} deselected**, Linux {result['machine']}/Python {result['python']}. Clean before/after identity and container retirement verified. This is the architecture scope, not the full affected suite.
- Earlier image-template scope is a qualified composition: 382 passing cases and three failures on the original source, followed by the three repaired cases passing on a2. No single fresh 385-pass run is claimed. The original 73-pass/five-failure receipt remains RED; the four corrected fixture cases and 40 ordering/physical-operation cases retain their own passing receipts.
- Ordinary merge preserves all a2 nonmetadata inputs except the six exact reviewed PR142 product/test files. All 476 import/package/fixture blobs of the 40-case scope match its executed supplier; the 21 closed router source pins and original manifest/context/SafeBox builders match a2. No passing scopes were replayed. H1–H5 input/callee qualification is source evidence, not a new 1,325-test pass.
- Result carrier `{carrier}` changes HANDOFF only; all executed product, tests and AGENTS bytes remain exact. Earlier bounded source9b/44-case and retained context checks remain historical evidence in their original scope.

This remains a dependency-held draft. Root coordinates current train rebuild, the full affected and authoritative gates, native ARM IMAGE/Root controls, actual build/release/deployment and verified main merge. The original ARM default-500ms STOP failure, physical CLI terminal completion and full Phase5/6 acceptance remain open. No per-PR merge ACK, LIVE approval or router-data change is implied.
'''
bp = q / 'PR136_BODY_CURRENT.txt'
bp.write_text(body, encoding='utf-8', newline='')
subprocess.run([gh, 'pr', 'edit', '136', '--repo', 'prositesa/crypto', '--body-file', str(bp)], check=True)
after = json.loads(subprocess.check_output([gh, 'pr', 'view', '136', '--repo', 'prositesa/crypto', '--json', 'body,title,headRefOid,isDraft,url'], encoding='utf-8'))
assert after['headRefOid'] == carrier and after['isDraft'] is True
assert after['title'] == before['title'] and after['body'] == bp.read_bytes().decode('utf-8')
vp = q / 'PR136_ARCHITECTURE_BODY_VERIFIED_E11.json'
vp.write_text(json.dumps(after, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'carrier': carrier, 'native_counts': counts, 'terminal_sha256': hashlib.sha256(terminal_path.read_bytes()).hexdigest(), 'qualifier_sha256': hashlib.sha256(qp.read_bytes()).hexdigest(), 'PR136_verified_sha256': hashlib.sha256(vp.read_bytes()).hexdigest()}, indent=2))
