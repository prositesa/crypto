import base64
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
head = 'b2d8e0bb5e6dafebdaacfe31cecbd3b26fbb7263'
label = 'ROOT136-ARCH-b2d8'
assert subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip() == head
assert not subprocess.check_output(['git', '-C', str(w), 'status', '--porcelain'], encoding='utf-8').strip()
pg_path = q / 'PG_UNION_b2d8_RECEIPT.json'
pg = json.loads(pg_path.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert pg['before']['head'] == pg['after']['head'] == head
assert hashlib.sha256((r / '_wf/claude-85437152/pregate.py').read_bytes()).hexdigest() == pg['after']['tool_sha256']
for relative, digest in pg['after']['plans'].items():
    assert hashlib.sha256((r / relative).read_bytes()).hexdigest() == digest
prep_path = q / 'ARCHITECTURE_SELECTOR_AST_PREP_E11.json'
prep = json.loads(prep_path.read_text(encoding='utf-8'))
assert prep['head'] == head and prep['reserved_request_param_names'] is False
for relative, row in prep['files'].items():
    assert hashlib.sha256((w / relative).read_bytes()).hexdigest() == row['sha256']
prior = json.loads((q / 'PRE_ARCH_LIVE_COORDINATION_READ.json').read_text(encoding='utf-8'))
remote = json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe', 'api', 'repos/prositesa/crypto/contents/docs/HANDOFF.md?ref=main'], encoding='utf-8'))
text = base64.b64decode(remote['content']).decode('utf-8')
extract = lambda text: [line for line in text.splitlines() if (line.startswith('- **ANSWER 2026-11-08') and 'CLAUDE' in line) or line.startswith('- **CLAUDE')]
assert extract(text) == extract('\n'.join(prior['current_relevant_lines'])), 'New Claude coordination requires review before starting.'
busy = subprocess.check_output(['docker', 'ps', '--format', '{{.ID}} {{.Names}} {{.Label "trader.linux-gate.label"}}'], encoding='utf-8').splitlines()
assert len(busy) < 4, 'No fifth Docker slot.'
assert not any(label in line for line in busy)
assert not (r / '.cache/integration/receipts' / f'{label}.json').exists(), 'Never overwrite an old receipt.'
command = ['C:/Python314/python.exe', '-I', str(r / '_wf/claude-85437152/run_with_receipt.py'), str(w), label, 'pytest', '--leg', 'A', '--label', label, '--', '-x', 'tests/architecture']
dispatch = {'status': 'ROOT_RELEASED_ONE_SLOT_OFFICIAL_ARCHITECTURE_DISPATCH', 'utc': datetime.now(UTC).isoformat(), 'head': head, 'command': command, 'pg_receipt_sha256': hashlib.sha256(pg_path.read_bytes()).hexdigest(), 'selector_ast_sha256': hashlib.sha256(prep_path.read_bytes()).hexdigest(), 'fresh_main_document_blob': remote['sha'], 'Claude_announcement_unchanged_since_model_read': True, 'latest_Claude_read': '03:58 targetedARMqueued/Train7rebuildwaits, no exclusivefullannouncement', 'busy_before': busy, 'no_phase_mergeACK': True}
(q / 'ARCHITECTURE_NATIVE_DISPATCH_E11.json').write_text(json.dumps(dispatch, indent=2) + '\n', encoding='utf-8')
raise SystemExit(subprocess.run(command, cwd=r).returncode)
