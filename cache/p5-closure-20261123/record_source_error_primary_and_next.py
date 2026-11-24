"""Record actual first-error evidence and the next finite source ownership."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('probe_result_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('probe_result_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
label = 'DIAG-P5-SOURCE-358ce6-ERROR'
area = CANON / '.cache/integration/p5-continuity-20261124/writer-cost-baseline' / label
assert json.loads((area / 'archive.json').read_text())['sha256'] == '85d5723b40abcbbcd36c4701a70dc1cc5877574bff7be459ab642e41215e3c1d'
assert json.loads((area / 'cleanup.json').read_text())['removed']
text = (CANON / '.cache/integration/receipts' / (label + '.stdout.txt')).read_text(encoding='utf-8')
proof = "SYSTEM-SOURCE-ERROR-CONTROL {'body_complete': True, 'body_error_type': None, 'injected_work': True, 'accounted': 1, 'retired': 1, 'runtime_failure_is_injected': True, 'close_error_is_injected': True}"
assert proof in text and '1 failed in 15.57s' in text
result = (' Actual one-case diagnostic358ce62 is terminal RED1/15.57s, archive85d5723b, '
    'source unchanged and official owned cleanup complete. Its scalar snapshot proves '
    'ALL original body assertions completed, no body error, actual injected work accounted1 '
    'and retired1, runtime failure and close error both the original injected object. '
    'The remaining failure is solely original admission.close refusing this intentionally '
    'retired runtime. ROOT DESIGN LOCAL-EXPECTED-RETIRED-ADMISSION-CLEANUP-20261125: '
    'source owner prepares CACHE-only local handling in the SAME test function; original '
    'close still called exactly once and must raise the exact expected lifetime error only '
    'for the actual admission after all body assertions, then original funding/hub/peer/'
    'cycle.finish cleanup must complete. Other admissions/body failures remain unchanged; '
    'no private closed-field mutation or shared-helper/product change. Source edit waits '
    'Root concrete-patch ACK. Core separately prepares CACHE-only P5-PLAN-RETURN-AND-VERIFY-COST-20261124 '
    'for exact original plan None return location/scalar locals and15 bounded inclusive cost '
    'categories; no source writes until finite release/Root ACK. This is not a passed test '
    'or phase acceptance; original x86 cover debt/native generic plan refusal persist.')

def update(repo):
    path = repo / 'docs/HANDOFF.md'
    before = path.read_bytes()
    rows = before.decode('utf-8').splitlines(keepends=True)
    for i, row in enumerate(rows):
        if row.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-'):
            old = ('Body outcome is not yet proven; no suppression or cleanup success inferred. Source owner may add ONLY the reviewed one-test first-error diagnostic39b62265 on its branch, keeping all original assertions/calls/product bytes; Root will run one changed case after static/direct review. ')
            assert old in row
            rows[i] = row.replace(old, '') .rstrip() + result + '\n'
        elif row.startswith('| P5-FILL-PROTECTION-20261124 |'):
            rows[i] = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | ec2 reuse/race controls3PASS. Diagnostic358 wholeRED85d5 but all original body assertions passed/accounted1/retired1; only expected failed-runtime admission cleanup remains. Same-function local fixture fix CACHE proposal pending RootACK. Core CACHE exact plan-return/verify-cost proposal; no source edits. Original x86 cover debt4b2a/native generic plan refusal08d9 and all18/full gates/release/deploy OPEN. |\n'
        elif row.startswith('- **Current P5 source:**'):
            rows[i] = row.replace('Error-control one-test diagnostic successor in progress', 'Error diagnostic358 terminalRED proves original body complete/accounted1/retired1; local fixture cleanup fix CACHE-only pending ACK')
        elif row.startswith('| Phase5 full closure |'):
            rows[i] = row.replace('One-test first-error probe and measured next plan/consume cause pending', 'First-error probe proves body complete; local cleanup fixture fix and exact plan/verify-cost probes pending')
    assert sum(line.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-') for line in rows) == 1
    assert path.read_bytes() == before
    path.write_text(''.join(rows), encoding='utf-8', newline='\n')
    path = repo / 'docs/evidence/phase-5/report.md'
    before = path.read_bytes()
    old = 'injected SYSTEM failure test cleanup masks body status with PAPER_RUNTIME_LIFETIME_CHANGED, so one bounded first-error diagnostic is next.'
    new = 'injected SYSTEM failure test remains RED overall, but actual diagnostic358/85d5723b proves every original body assertion passed/accounted1/retired1 with original injected failure retained; only original admission cleanup refuses the intentionally retired runtime. A bounded same-function fixture cleanup fix and exact plan-return/verify-cost measurements are next.'
    text = before.decode('utf-8')
    assert text.count(old) == 1
    assert path.read_bytes() == before
    path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')

files = ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
for repo, destination in ((ROOT, 'HEAD:claude/p5-path-merge'), (COORD, 'HEAD:main')):
    assert not g.git(repo, 'status', '--porcelain')
    if repo == COORD:
        g.git(repo, 'fetch', 'origin', 'main')
        g.git(repo, 'merge', '--ff-only', 'origin/main')
    before = g.git(repo, 'rev-parse', 'HEAD')
    update(repo)
    c.pipeline(repo, 'docs: record genuine source error body proof and bounded next repairs', files, destination, g.runner, expected_head=before)
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text(encoding='utf-8'))
value.update(p5_root_head=g.git(ROOT, 'rev-parse', 'HEAD'), main_pointer_head=g.git(COORD, 'rev-parse', 'HEAD'), root_active_diagnostic=None, p5_error_control_probe={'head':'358ce62e87f13cbdf4f9165b9c1783de0f3cdb1a', 'terminal_exit':1, 'body_complete':True, 'body_error':None, 'accounted':1, 'retired':1, 'archive':'85d5723b40abcbbcd36c4701a70dc1cc5877574bff7be459ab642e41215e3c1d', 'all_owned_cleanup':True, 'remaining':'local test admission cleanup after intended runtime failure'}, next='Root ACK finite local cleanup fix and Core exact plan-return/verify-cost observer once concrete CACHE patches ready; static/review then only changed diagnostics, original real5s6s and all18/full gates retained.', phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('extract_source_reuse_after.py', 'review_source_error_probe_358.py', 'configure_source_error_probe_358.py', 'record_source_error_primary_and_next.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'root_head':value['p5_root_head'], 'main_pointer':value['main_pointer_head'], 'body_complete':True, 'test_overall':'RED', 'phase_acceptance':False}))
