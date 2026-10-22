"""Adapt the already closed ordinary-whole evidence auditor for this exact epoch."""
import ast
import hashlib
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
old = R / '.cache/p4-impl/R11/resume-20261019/coin-m-funding-knowledge-foundation-v1/audit_facts_whole_completed_root_v1.py'
text = old.read_bytes().decode()
for before, after in [
 ('facts-whole-before-root-v1.json', 'actual2-whole-before-root-v1.json'),
 ('facts-whole-host-result-root-v1.json', 'actual2-whole-host-result-root-v1.json'),
 ('facts-whole-host.stdout.txt', 'actual2-whole-host.stdout.txt'),
 ('facts-whole-host.stderr.txt', 'actual2-whole-host.stderr.txt'),
 ('facts-whole-completed-root-audit-v1.json', 'actual2-whole-completed-root-audit-v1.json'),
 ("str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py')", "str(root/'.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py')"),
 ("prior=root/'.cache/linux-gate/R11-QUALITY-FUNDING-CANONICAL/run-0002'", "prior=Path(freeze['prior_green_directory'])"),
 ("len(freeze['pins'])==982", "len(freeze['pins'])==984"),
 ('len(inventory())==983', 'len(inventory())==985'),
 ("['snapshot']['files']==983", "['snapshot']['files']==985"),
 ('counts.get(\'passed\',0)>=24567', 'counts.get(\'passed\',0)>=24625'),
 ('source982_SAME2_inventory983_hashonly_HEAD_origin_cleanstatus_exact', 'source984_SAME2_inventory985_hashonly_HEAD_origin_cleanstatus_exact')]:
 assert before in text, before
 text = text.replace(before, after)
text = text.replace("assert counts.get('passed',0)>=24625", "assert counts.get('passed',0)>=24625\n    assert counts['passed'] == old['outcomes']['passed'] + 74")
ast.parse(text)
out = H / 'audit_actual2_whole_completed_root_v1.py'; assert not out.exists()
out.write_bytes(text.encode())
print({'auditor': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'executed': False})
