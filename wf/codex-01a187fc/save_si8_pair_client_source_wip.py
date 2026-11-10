from pathlib import Path
import ast
import concurrent.futures
import datetime
import hashlib
import json
import re
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/si8-root-pair-client'
C = R / '.cache/claude-85437152/si8'
files = ['deploy/router/safebox_state.py', 'deploy/router/supervisor_image.py', 'src/trader_safebox/approve/pairing.py', 'tests/safebox/approve/test_pairing.py', 'tests/safebox/approve/test_pairing_root_reference.py', 'tests/unit/deploy/test_safebox_pair_client.py']
for path in files:
    assert (W / path).is_file()
    tree = ast.parse((W / path).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args and isinstance(node.args[0], ast.Constant):
            assert 'request' not in [x.strip() for x in str(node.args[0].value).split(',')]
mf = W / 'src/trader_safebox/data/MANIFEST.toml'
before_mf = mf.read_bytes()
old = tomllib.loads(before_mf.decode('utf-8'))
text = before_mf.decode('utf-8').replace('\r\n', '\n')
changed = ['src/trader_safebox/approve/pairing.py', 'tests/safebox/approve/test_pairing.py']
for path in changed:
    rows = [row for row in old['file'] if row['path'] == path]
    assert len(rows) == 1 and rows[0]['kind'] == 'FILE'
    old_hash = rows[0]['sha256']
    new_hash = hashlib.sha256((W / path).read_bytes()).hexdigest()
    pattern = '(path = "' + re.escape(path) + '"\\nkind = "FILE"\\nsha256 = ")' + old_hash + '(")'
    text, count = re.subn(pattern, lambda match: match.group(1) + new_hash + match.group(2), text)
    assert count == 1
new_path = 'tests/safebox/approve/test_pairing_root_reference.py'
assert not any(row['path'] == new_path for row in old['file'])
text += '\n\n[[file]]\npath = "' + new_path + '"\nkind = "FILE"\nsha256 = "' + hashlib.sha256((W / new_path).read_bytes()).hexdigest() + '"\n'
new = tomllib.loads(text)
old_rows = {row['path']: row for row in old['file']}
new_rows = {row['path']: row for row in new['file']}
assert len(new_rows) == len(old_rows) + 1
assert set(new_rows) - set(old_rows) == {new_path}
assert {k: v for k, v in old.items() if k != 'file'} == {k: v for k, v in new.items() if k != 'file'}
for path, row in old_rows.items():
    expected = {**row, 'sha256': hashlib.sha256((W / path).read_bytes()).hexdigest()} if path in changed else row
    assert new_rows[path] == expected
assert mf.read_bytes() == before_mf
mf.write_text(text, encoding='utf-8', newline='\n')
proof = {'old_files': len(old_rows), 'new_files': len(new_rows), 'changed_hash_rows_only': changed, 'new_file': new_path, 'all_other_rows_fields_and_rules_exact': True, 'sha256': hashlib.sha256(mf.read_bytes()).hexdigest()}
(C / 'ROOT_PAIR_MANIFEST_WIP_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n')
commands = [
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'check', *files],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe', 'format', '--check', *files],
    ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-m', 'mypy', '--strict', *files],
]
def check(index: int) -> dict[str, object]:
    done = subprocess.run(commands[index], cwd=W, capture_output=True, text=True, encoding='utf-8')
    (C / f'ROOT_PAIR_WIP_STATIC_{index}.stdout.log').write_text(done.stdout, encoding='utf-8', newline='\n')
    (C / f'ROOT_PAIR_WIP_STATIC_{index}.stderr.log').write_text(done.stderr, encoding='utf-8', newline='\n')
    return {'check': index, 'exit': done.returncode, 'stdout': done.stdout[-2500:], 'stderr': done.stderr[-1500:]}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(check, range(3)))
(C / 'ROOT_PAIR_WIP_STATIC_RESULT.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8', newline='\n')
assert all(row['exit'] == 0 for row in results), results
agents = W / 'AGENTS.md'
before = agents.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
rule = '- Root confirmation after a preview must bind the existing immutable request ID in the same conditional database write; a reusable display code alone cannot identify the earlier preview. Keep internal references/tokens out of terminal output, preserve legacy web semantics, and report uncertain replies without resubmitting the decision.\n\n'
anchor = '## 5. Before you stop (or when a usage limit is near)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, rule + anchor, 1)
assert agents.read_bytes() == before
agents.write_text(s, encoding='utf-8', newline='\n')
ledger = W / 'docs/spec/mistakes-ledger.md'
before = ledger.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
s += '\n\n## SI8 Root preview identity and persistent Root framing (2026-11-10)\n\nThe unfinished IMAGE wrapper routed pair commands to init. Root pair replies use a persistent plain-frame socket; the import helper sends three descriptor rights and waits for EOF, so reusing it would misclassify a committed decision. The new closed client reads one original frame, authenticates the same role/daemon across the public y/n preview and sends the retained request_id conditionally; code expiry/reuse cannot redirect that decision. The internal reference, cookies, tokens and raw frames are never terminal output. New SQLite controls include fresh time under BEGIN IMMEDIATE, exact expiry/reuse, one concurrent winner and lost observer response. SOURCE WIP: six-file statics GREEN, 86 client and 11 server runtime cases UNRUN; no native Root admission, actual device approval, image/deploy or full-phase acceptance. Earlier preparation style/type/proof failures remain in source packets; no oracle or product deadline was relaxed.\n'
assert ledger.read_bytes() == before
ledger.write_text(s, encoding='utf-8', newline='\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON: SI8 currentSOURCE_WIP authored on SAMEclaude/p5-si8-compose/base2ab: Root actualclosedIMAGE pair dispatch+plainnoFD/persistentoneframe client, originalRoot/role/source/daemon custody, publicpreview/y-n andconditionalexistingrequest_id/no retry/privateoutput; UID realSQL conditionalRoot branch+11newcases, E11 realsocket+MODELedCLI86newcases. All6currentfiles Ruff/format/Mypy GREEN; old55statefunctions exact, old130IMAGE except2line_wrapperdispatch inverseexact; Kernel8aa667 UNCHANGED. MF ONLY2actualSHA rows+newtestmember, allotherfields/rules exact. All97newruntimecases UNRUN, originalRoot/server/socketcomposition/kernel identity tests remainrequired; no ROOTauthority/native/image/merge/deploy/device/SMTP/LIVE orphaseacceptance. Next ONE currentPG+meaningfulnew97 andaffectedlegacyRootpair/wrapper/manifest scope on frozenSource, integratedsamebatchreview and nativegovernedproof later. Canonicalcachepackets9fef812e/ROOT_PAIR_CLIENT_CURRENT_INVERSE/ROOT_PAIR_MANIFEST_WIP_PROOF; RootsoleGit/MANIFESTwriter, source/saved testsheld.\n'
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
rows = s.splitlines(keepends=True)
indices = [i for i, row in enumerate(rows) if row.startswith('| P5 SI8 safe-box page composition |')]
assert len(indices) == 1
rows[indices[0]] = '| P5 SI8 safe-box page composition | Root01a187fc client / UID SQL / E11 clienttests / win-naji | CurrentSOURCE_WIP Rootpair CLI+conditionalexistingrequest_id authored,6fileRuff/format/MypyGREEN;11server+86client runtimeUNRUN. MF2hashes+1newmember only; Kernelunchanged. CurrentPG/new97+affectedlegacy/nativeActor/image/review/release/fullSI8 stillOPEN; laterkeys/account/limits/mail/DEVICE_PAIRED untouched. No actualdevice/router/LIVE act. |\n'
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
record = {'head': head, 'worktree': str(W), 'status': 'SOURCE_WIP_STATIC6_GREEN_RUNTIME97_UNRUN', 'source_hashes': {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in files}, 'manifest_proof': proof}
(C / 'ROOT_PAIR_CLIENT_SOURCE_WIP.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print('SI8_SOURCE_WIP_SAVED', head)
