from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
gh = 'C:/Program Files/GitHub CLI/gh.exe'
executed = 'b2d8e0bb5e6dafebdaacfe31cecbd3b26fbb7263'
carrier = 'ff528ede3c033f7fc7953ddf6813228613dc63f1'
assert subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip() == carrier
assert subprocess.check_output(['git', '-C', str(w), 'diff', '--name-only', executed, carrier], encoding='utf-8').strip() == 'docs/HANDOFF.md'
assert not subprocess.check_output(['git', '-C', str(w), 'status', '--porcelain'], encoding='utf-8').strip()
packet_path = q / 'TERMINAL_ARCHITECTURE_E11.json'
packet = json.loads(packet_path.read_text(encoding='utf-8'))
assert packet['head'] == executed and packet['status'] == 'GREEN_BOUNDED_ARCHITECTURE'
assert packet['native']['outcomes'] == {'passed': 1408}
before = json.loads(subprocess.check_output([gh, 'pr', 'view', '136', '--repo', 'prositesa/crypto', '--json', 'body,title,headRefOid,isDraft'], encoding='utf-8'))
(q / 'PR136_BODY_BEFORE_ARCHITECTURE_RESULT.json').write_text(json.dumps(before, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
assert before['headRefOid'] == carrier and before['isDraft'] is True
body = f'''IMAGE validation binds the actual captured Git source to the existing context producer and exact Docker COPY census, including SafeBox artifacts. The current V2 source census includes all 21 closed router inputs; historical V1 receipts retain their original 13-input scope. The tracked bootstrap example preserves the installed runtime path and bytes, while strict source, wheel, context and COPY checks remain in place.

This branch now ordinarily includes reviewed PR142 account-operation repairs. Validate the genuine HUMAN journal tip and retain INTENT before local STATUS cleanup; register the new pending operation after previous operations retire. Cleanup failure retains UNKNOWN without RUN. This introduces no physical sign-out/removal completion claim or new authority.

Current qualification:
- Executed source `{executed}`: default pregate GREEN static, **188 affected paths** printed with exact tool/plan/source identity. The complete affected native scope remains required before a full gate.
- Official `ROOT136-ARCH-b2d8`: **1,408 passed, 0 failed, 0 skipped, 0 deselected**, Linux x86_64/Python 3.14.8. Clean before/after identity and container retirement verified. This is the architecture scope, not the full affected suite.
- Earlier image-template scope is a qualified composition: 382 passing cases and three failures on the original source, followed by the three repaired cases passing on a2. No single fresh 385-pass run is claimed. The original 73-pass/five-failure receipt remains RED; the four corrected fixture cases and 40 ordering/physical-operation cases retain their own passing receipts.
- Ordinary merge preserves all a2 nonmetadata inputs except the six exact reviewed PR142 product/test files. All 476 import/package/fixture blobs of the 40-case scope match its executed supplier; the 21 closed router source pins and original manifest/context/SafeBox builders match a2. No passing scopes were replayed. H1–H5 input/callee qualification is source evidence, not a new 1,325-test pass.
- Result carrier `{carrier}` changes HANDOFF only; all executed product, tests and AGENTS bytes remain exact. Earlier bounded source9b/44-case and retained context checks remain historical evidence in their original scope.

This remains a dependency-held draft. Root coordinates current train rebuild, the full affected and authoritative gates, native ARM IMAGE/Root controls, actual build/release/deployment and verified main merge. The original ARM default-500ms STOP failure, physical CLI terminal completion and full Phase5/6 acceptance remain open. No per-PR merge ACK, LIVE approval or router-data change is implied.
'''
body_path = q / 'PR136_BODY_CURRENT.txt'
body_path.write_text(body, encoding='utf-8', newline='')
subprocess.run([gh, 'pr', 'edit', '136', '--repo', 'prositesa/crypto', '--body-file', str(body_path)], check=True)
after = json.loads(subprocess.check_output([gh, 'pr', 'view', '136', '--repo', 'prositesa/crypto', '--json', 'body,title,headRefOid,isDraft,url'], encoding='utf-8'))
assert after['headRefOid'] == carrier and after['isDraft'] is True
assert after['title'] == before['title'] and after['body'] == body_path.read_bytes().decode('utf-8')
verified_path = q / 'PR136_ARCHITECTURE_BODY_VERIFIED_E11.json'
verified_path.write_text(json.dumps(after, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
(q / 'POST_PUSH_PR_READBACK_PREPARATION_HISTORY.json').write_text(json.dumps({'status': 'GUARD_STOP_BEFORE_BODYWRITE_PRESERVED_FRESH_VERIFICATION_COMPLETE', 'first_call_chunk': '96832f', 'first_guard': 'head/draft comparison failed; originalpayload was notsaved, so exactcauseUNKNOWN. No product or extraHFcommit.', 'fresh_read': '01bbfb confirms exactff528/DRAFT/OPEN; freshcompletehelper rechecks exactexpectedhead beforebodywrite.', 'fix_to_cache_helper': 'Save remote metadata payload before guard for futurediagnosis; no blindretry/guess.', 'body_verification': 'Exact actualUTF8filebytes, newline empty/CRLF-aware'}, indent=2) + '\n', encoding='utf-8')
qualifier = q / 'ARCHITECTURE_RESULT_DOC_CARRIER_QUALIFICATION_E11.json'
print(json.dumps({'carrier': carrier, 'terminal_sha256': hashlib.sha256(packet_path.read_bytes()).hexdigest(), 'qualifier_sha256': hashlib.sha256(qualifier.read_bytes()).hexdigest(), 'PR136_verified_sha256': hashlib.sha256(verified_path.read_bytes()).hexdigest(), 'receipt_sha256': packet['receipt']['sha256'], 'raw_sha256': packet['raw']['sha256'], 'PG_sha256': packet['pregate']['sha256']}, indent=2))
