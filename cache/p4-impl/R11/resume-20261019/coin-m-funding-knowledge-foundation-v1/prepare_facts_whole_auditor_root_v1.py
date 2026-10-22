"""Prepare terminal-only whole artifact review from the closed prior whole reviewer."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent
oldpath = H.parent / 'native-quality-funding-joint15-v1/audit_combined_whole2_root_v1.py'
old = oldpath.read_text(encoding='utf-8')
changes = {
 'combined-whole2-before.json': 'facts-whole-before-root-v1.json',
 'combined-whole2-host-result.json': 'facts-whole-host-result-root-v1.json',
 'combined-whole2-host.stdout.txt': 'facts-whole-host.stdout.txt',
 'combined-whole2-host.stderr.txt': 'facts-whole-host.stderr.txt',
 "len(freeze['pins'])==980": "len(freeze['pins'])==982",
 "len(inventory())==981": "len(inventory())==983",
 "files']==981": "files']==983",
 "freeze['label']/'run-0002'": "freeze['label']/'run-0001'",
 "summary['run']=='run-0002'": "summary['run']=='run-0001'",
 '.cache/linux-gate/R11-GUARD-BINDING/run-0002': '.cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0002',
 "counts.get('passed',0)>=24561": "counts.get('passed',0)>=24567",
 'combined-whole2-completed-root-audit.json': 'facts-whole-completed-root-audit-v1.json',
 'source980_SAME2_inventory981_hashonly_HEAD_origin_cleanstatus_exact': 'source982_SAME2_inventory983_hashonly_HEAD_origin_cleanstatus_exact'}
new = old
for before, after in changes.items():
    assert before in new, before
    new = new.replace(before, after)
ast.parse(new)
out = H / 'audit_facts_whole_completed_root_v1.py'; assert not out.exists()
out.write_bytes(new.encode())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
diffpath = H / 'facts-whole-root-auditor-only.diff'
diffpath.write_bytes(''.join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile='prior_closed_whole2_auditor', tofile=out.name)).encode())
receipt = H / 'facts-whole-root-auditor-preparation-v1.json'; assert not receipt.exists()
receipt.write_bytes((json.dumps({'status': 'PREPARED_NOT_EXECUTED_CURRENT_WHOLE_PARTIAL_LOGS_NEVER_READ', 'source_prior_auditor_sha256': sha(oldpath), 'new_auditor_sha256': sha(out), 'diff_sha256': sha(diffpath), 'changes': changes, 'runtime_counts': 'UNKNOWN until announced host terminal; lower bound24567 only, not a forecast pass credit', 'execution_requires': 'Root own whole host terminal then run this auditor; independent peer closure required before edits/acceptance', 'no_product_import_collection_test_container_or_current_partial_log_read': True}, indent=2) + '\n').encode())
print(json.dumps({'auditor_sha256': sha(out), 'preparation_sha256': sha(receipt), 'executed': False}))
