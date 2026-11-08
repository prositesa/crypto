import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
FILE = 'src/trader/store/repos/execution.py'
base = '091120473'

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()

def dump(source):
    return ast.dump(ast.parse(source), include_attributes=False)

proposal = json.loads((Q / 'ABSENCE_REMEDY_PROPOSAL.json').read_text(encoding='utf-8'))
before = git('show', base + ':' + FILE)
after = (WT / FILE).read_text(encoding='utf-8').rstrip()
assert after.count(proposal['proposed']) == 1
assert after.count('    MAX_SQL_INT,\n') == 1
inverse = after.replace(proposal['proposed'], proposal['old']).replace('    MAX_SQL_INT,\n', '')
assert inverse == before
assert dump(inverse) == dump(before)
changed = git('diff', '--name-only', base, '--', 'src', 'tests').splitlines()
assert changed == [FILE], changed
scope = json.loads((Q / 'ABSENCE6B_SCOPE.json').read_text(encoding='utf-8'))
test_file = 'tests/unit/execution/test_position_absence_cut.py'
assert hashlib.sha256((WT / test_file).read_bytes()).hexdigest() == scope['test_sha256']
assert not git('diff', base, '--', 'tests')
data = {
    'grade': 'SOURCE_ONLY_EXACT_ONE_CONSUMER_IMPORT_INVERSE_NATIVE_AFTER_UNRUN',
    'claim_head': git('rev-parse', base),
    'product_before': '536511c8c4f2c8cb0967966561a448ceb23b325d',
    'native_measured_cause_head': '96538f3c0780fa56543802e923533cb10c9c98d0',
    'cause_packet_sha256': hashlib.sha256((Q / 'ABSENCE_CAUSE.json').read_bytes()).hexdigest(),
    'proposal_sha256': hashlib.sha256((Q / 'ABSENCE_REMEDY_PROPOSAL.json').read_bytes()).hexdigest(),
    'source_path': FILE,
    'before_source_sha256_normalized': hashlib.sha256(before.encode()).hexdigest(),
    'after_source_sha256_normalized': hashlib.sha256(after.encode()).hexdigest(),
    'whole_module_inverse_source_exact': inverse == before,
    'whole_module_inverse_ast_exact': dump(inverse) == dump(before),
    'all_other_product_files_unchanged': True,
    'all_existing_test_files_unchanged': True,
    'six_original_selector_scope_and_test_bytes_exact': scope,
    'delta': 'Only expected raw-host comparison in position_absence_pending replaced with strict original SQL Count capture type/range; existing MAX_SQL_INT models import. Original proof.body/CAS/FULL/ownership/effects/marker checks exact.',
    'statics': {'ruff_check': 'GREEN', 'ruff_format_check': 'GREEN', 'strict_mypy': 'GREEN1'},
    'preparation': 'Initial static command used absent worktree-local venv; no static tool ran. Corrected to existing canonical venv, all three checks passed. Not a product finding.',
    'pending': 'Current defaultPG, meaningful6native after Root resource release and concrete UID independent safety findings addressed; no full Source/phase acceptance.'
}
target = Q / 'ABSENCE_FIX_PROOF.json'
target.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(target.read_bytes()).hexdigest())
