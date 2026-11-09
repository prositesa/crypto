import ast
import hashlib
import json
from pathlib import Path
import subprocess
from datetime import UTC, datetime

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/schema-6e1-union-v1/active-current155-v1/current-read-frontier-v1'
head = '23d70e68f3470812bf4e931bc4deda4de823d760'
test = 'tests/unit/service/test_native_paper_initial_state.py'
def git(*args):
    return subprocess.check_output(['git', '-C', str(W), *args])
assert git('rev-parse', 'HEAD').decode().strip() == head
assert not git('status', '--porcelain').strip()
assert hashlib.sha256((W/test).read_bytes()).hexdigest() == '071a4b77cccd7357117c4385a6e0e31d3c15a206a1c8a30e14463f928581e66a'
assert not git('diff', '107ecadb28527d1484d083fe0ec6e4ff4c544c40', head, '--', 'src', 'deploy', 'scripts').strip()
old = ast.parse(git('show', 'fe4ac993990a9b3d3ad06d5792086bd7ca7ca1f8:'+test).decode('utf-8'))
new = ast.parse((W/test).read_text(encoding='utf-8'))
omit = {'_CurrentReadObservation', 'observe_original_current_read_failure'}
old.body = [n for n in old.body if getattr(n, 'name', None) not in omit]
new.body = [n for n in new.body if getattr(n, 'name', None) not in omit]
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
pg = json.loads((Q/'PG_COALESCED_23D_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert pg['before'] == {**pg['after'], 'utc': pg['before']['utc']}
assert pg['before']['head'] == head
doc = {'grade': 'CLOSED0_SOURCE_ONLY', 'reviewer': 'Root01a187fc independent SAME batch delta', 'head': head, 'checks': ['Full observer and complete fe4->23d delta read', 'Only two diagnostic nodes differ in whole test module AST; original case/oracles/Root-return callback unchanged', 'All src/deploy/scripts exact107', 'Unique clause lines coalesced, repeated count saturates independently; unchanged call64/event256 caps', 'Matched exact failed frame preserves scalar lifetime/original direct-return booleans when clause path UNKNOWN', 'No retained frame/root/value, no re-read, same original exception/rethrow and unconditional monitor retirement', 'Current PG exit0/CLEAN171/tool/plans/head/index inputs verified'], 'native': 'UNRUN changed failedONE only; original FE4 RED/overflowUNKNOWN retained', 'phase_acceptance': False}
p = Q/'ROOT_COALESCED_DIAGNOSTIC_REVIEW.json'
p.write_text(json.dumps(doc, indent=2)+'\n', encoding='utf-8', newline='\n')
sha = hashlib.sha256(p.read_bytes()).hexdigest()
h = R/'docs/HANDOFF.md'
oldh = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO E11/CLAUDE/UID/RECON/ROOT: Root SAMEdelta diagnosticreview CLOSED0_SOURCE23d, ROOT_COALESCED_DIAGNOSTIC_REVIEW SHA{sha}; independentwholeASTminus2nodes exactFE4/allproduction107exact/currentPG171CLEAN/toolplansheld. Fixedobserver coalescesactualduplicateLINE, independent64call/256event caps, actualfailedframe/scalarflags preservedwhenpathUNKNOWN; no productchange/re-read/guardwaiver. Root STARTS ONLY ROOT-ACTIVE-READ-23D-DIAG-ARM actualfailedACTIVE_ONE onfrozen23d; no149trackededits untilterminal. Financial repeatedmetadata proposal read-only active; no newkernel31/38 replay. Whole5/6OPEN.'
newh = oldh.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n'+line+'\n', 1)
assert h.read_text(encoding='utf-8') == oldh
h.write_text(newh, encoding='utf-8', newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'], cwd=R, check=True)
subprocess.run(['git','commit','-m','Qualify corrected native final-read diagnostic'], cwd=R, check=True)
subprocess.run(['git','push','origin','HEAD'], cwd=R, check=True)
print(sha)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8', str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),'ROOT-ACTIVE-READ-23D-DIAG-ARM','router-pytest','--leg','A','--label','ROOT-ACTIVE-READ-23D-DIAG-ARM','--','tests/unit/service/test_native_paper_initial_state.py::test_genuine_fresh_s9_active_full_and_current_native_paper_market'],check=True)
