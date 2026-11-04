from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/wf_9d669769-6a3-9'
folder = root / '.cache/p6-full-closure/p6-current-safety-owner-integration-20261104/local-disk-fixture-repair'
folder.mkdir(exist_ok=True)
name = 'tests/unit/service/test_current_safety_owner_integration.py'
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
assert head == 'e3de93d0d4d7e7c97c9d1146ce5f5ff06deab4d8'
before = subprocess.check_output(['git', 'show', head + ':' + name], cwd=work)
after = (work / name).read_bytes()
(folder / 'original-test.py').write_bytes(before)
old = ast.parse(before.decode('utf-8'))
new = ast.parse(after.decode('utf-8'))
oracles = lambda tree: [ast.dump(node, include_attributes=False) for node in ast.walk(tree) if isinstance(node, ast.Assert)]
assert oracles(old) == oracles(new)
proof = {'state': 'FIXTURE_DATA_PATH_REPAIRED_NATIVE_PENDING', 'original_source': head, 'old_sha256': hashlib.sha256(before).hexdigest(), 'new_sha256': hashlib.sha256(after).hexdigest(), 'assertions_unchanged': True, 'cause': 'Short Unix-socket tmp fixture uses /tmp on Docker overlay. Real ExecutionStoreRuntime correctly rejects that filesystem. Only data_dir now uses official pytest local-disk scratch; all real filesystem policy remains unchanged.', 'original_x86': {'passed': 2, 'failed': 2, 'raw': '729ab0d18c5864ddf61f1eaf92b10adbc5d87ef01b343881feec145683130bc1'}, 'native_next': 'Only the changed two integration cases on x86 and official ARM policy projection. Existing listener cases unchanged and retained.'}
(folder / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
path = work / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
lines = text.splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('- **P6 actual Brain/Core safety-owner integration')]
assert len(matches) == 1
lines[matches[0]] = '- **P6 actual Brain/Core safety-owner integration CURRENT (ROOT01a187fc / win-naji):** Actual union e3de93d0/P5 733; scoped static GREEN/SAME source closed. Official ARM4 PASS 7b1fc8b5 qualified only 2261-file policy projection; first full-tree observer mismatch retained UNQUALIFIED. X86 first4: old listener2 PASS, new integration2 FAIL 729ab0d1 because short socket /tmp DATA lies on overlay; real Store guard correctly refuses. Test-only data_dir now uses pytest local-disk scratch; sockets remain short, all assertions unchanged, no production guard changes. Original bytes/proof retained under p6-current-safety-owner-integration-20261104/local-disk-fixture-repair. NEXT only changed2 native both legs, retain old2 by exact source/input bridge; final SIZE/gates/phase/P0 OPEN.'
rows = [i for i, line in enumerate(lines) if line.startswith('| P6 actual Brain + Core safety owner integration |')]
assert len(rows) == 1
lines[rows[0]] = '| P6 actual Brain + Core safety owner integration | ROOT01a187fc / win-naji | Actual e3 union; ARM4 qualified policy PASS; x862 old PASS/new2 overlay-path FAIL retained. Fixture DATA path repaired with identical assertions; changed2 native next, final gates/P0 OPEN. |'
summary = [i for i, line in enumerate(lines) if line.startswith('- ROOT current2026-11-04:')]
if summary:
    lines[summary[0]] = '- ROOT current2026-11-04: 5/6 FULL SCOPE OPEN. Current admin/safety733: 106 PASS each platform. P6 e3 ARM4 qualified policy PASS; x86 new2 filesystem-fixture FAIL, DATA path repaired/native pending. FinancialV3 11 PASS/1 FAIL each platform; positive repo-load TimeoutError under investigation, all original failures preserved. Kernel/EJ/live current whole gates running; no phase accepted. Cleanup verified 6387 local files/475709300B and 6052 current remote paths/98475663B; broader old-cache cleanup underway with exact preservation checks.'
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', '--', name, 'docs/HANDOFF.md'], cwd=work, check=True)
subprocess.run(['git', 'commit', '-m', 'test(service): keep real Store lifecycle data on gate local disk'], cwd=work, check=True)
subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=work, check=True)
