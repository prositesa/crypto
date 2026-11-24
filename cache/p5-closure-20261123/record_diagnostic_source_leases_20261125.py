from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g = module('lease_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('lease_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
note = ('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Root owns full Phase5 closure through draftPR216. '
    'Carrier runtime7e is unchanged by the ordinary current-main documentation merge ad103. '
    'Separate product0959/ec2 source reuse remains independently reviewed C0fc2a6b26 and static '
    'B15/Aempty GREEN108ab69f. Actual controls5PASS/1FAIL7cdf include all three real reuse/foreign-commit/'
    'own-rollback controls PASS. Original after consumer remains RED on x864b2a5b9d (verified '
    'cover-or-flat owed within5s) and native08d990a4 (generic plan STALE_MARKET_DATA after initial '
    'SYSTEM TX2, before first fill);18 actual router-load samples and all owned cleanup verified. '
    'Capture count2to1 is measured; exact plan refusal and deeper consume cause are not yet measured. '
    'Actual one-case diagnostic358/85d5723b proves every original body assertion/accounted1/retired1 '
    'and original error custody, but the test remains RED solely at intended retired-runtime '
    'admission cleanup. Cleanup source4ef606b2 is static GREEN B3/Aempty25734d5b, unrun. '
    'ROOT FINITE LEASES: p5_system_source_reuse owns only service/test_native_paper_system_journal.py '
    'for that local cleanup plus one private functional-config helper and one sync-wrapper input '
    'rebind proposal; additional helper stays CACHE until exact ACK. Reuse the actual audited '
    'history/two registered FJW gate rows/version+1 contract; startup_call must occur OFF LOOP '
    'before unchanged asyncio.run, with no new Task/thread. Other tests/product/shared helpers '
    'stay held. p5_waveb_core has SOURCE ACK260bcf66 for ONLY service/test_native_paper_fill_protection.py '
    'candidate3f493fa9 on new branch pinned ec2: own-ID localPY_RETURN3, bounded scalar None returns '
    'and15 inclusive Writer cost categories/max4jobs; claim/sync/static/SAME integrated review '
    'before Root changed x86/test3 measurement. Missing/compound/disabled data remain UNKNOWN; '
    'observer overhead NOT_ISOLATED. Original acceptance consumer/product5s6s and all real '
    'safety remain. No next performance product fix until actual cause. All18/full gates/mutations/'
    'final review/verified merge/release/deploy OPEN.')
row = ('| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | DraftPR216 carrier/runtime7e. '
    'Product0959 outside carrier; actual three reuse/race controls PASS, original x86/native '
    'consumer RED4b2a/08d9. Error diagnostic358 proves original body complete/accounted1/retired1; '
    'local cleanup4ef staticGREEN/unrun, functional off-loop helper CACHE pending ACK. Core source '
    'ACK260 owns ONLY fill_protection diagnostic on ec2, actual static/SAME review then Root '
    'x86/test3+load. No product deadline/safety change; all18/full acceptance OPEN. |')
repos = () if '--finish-only' in sys.argv else ((ROOT, 'HEAD:claude/p5-path-merge'), (COORD, 'HEAD:main'))
for repo, destination in repos:
    assert not g.git(repo, 'status', '--porcelain')
    if repo == COORD:
        g.git(repo, 'fetch', 'origin', 'main')
        g.git(repo, 'merge', '--ff-only', 'origin/main')
    before = g.git(repo, 'rev-parse', 'HEAD')
    path = repo / 'docs/HANDOFF.md'
    raw = path.read_bytes()
    rows = raw.decode('utf-8').splitlines(keepends=True)
    for prefix, value in (('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-', note), ('| P5-FILL-PROTECTION-20261124 |', row)):
        indices = [i for i, line in enumerate(rows) if line.startswith(prefix)]
        assert len(indices) == 1
        rows[indices[0]] = value + '\n'
    for i, line in enumerate(rows):
        if line.startswith('- **P5-PR216-CURRENT-MAIN-DOC-UNION-'):
            rows[i] = line.replace('Core plan-return/verify-cost proposal remains CACHE-only pending concrete patch ACK.', 'Core SOURCE ACK260bcf66 now covers only the diagnostic fill test on pinned ec2; independent review is in progress.')
    assert path.read_bytes() == raw
    path.write_text(''.join(rows), encoding='utf-8', newline='\n')
    c.pipeline(repo, 'docs: record disjoint P5 diagnostic leases and functional setup contract', ['docs/HANDOFF.md'], destination, g.runner, expected_head=before)
value_path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(value_path.read_text())
head = g.git(ROOT, 'rev-parse', 'HEAD')
value.update(p5_root_head=head, main_pointer_head=g.git(COORD, 'rev-parse', 'HEAD'), p5_diagnostic_preparation={'core':{'owner':'p5_waveb_core', 'status':'SOURCE_AUTHORIZED', 'base':'ec2d3cea04b76ebaba0b2b26d5803f04dc272741', 'candidate_sha256':'3f493fa9daa82d576838814a5107947704e5a273982ff91a0c85b558c2b968bd', 'file':'tests/unit/service/test_native_paper_fill_protection.py', 'runtime_launched':False}, 'system_error':{'owner':'p5_system_source_reuse', 'cleanup_source':'4ef606b210fd3f49250a8a3bd3e7cd429e1e3049', 'static_archive':'25734d5bff666b4489c0abca2acdcc5811681733fdec27fb7b31341bf1ebaaae', 'status':'OFF_LOOP_FUNCTIONAL_INPUT_HELPER_CACHE_PROPOSAL', 'file':'tests/unit/service/test_native_paper_system_journal.py', 'runtime_launched':False}}, phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_carrier_pr']['head'] = head
value_path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
(CANON / '.cache/p5-closure-20261123/record_diagnostic_source_leases_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'root_head':head, 'main_pointer':value['main_pointer_head'], 'disjoint_diagnostic_leases':2, 'phase_acceptance':False}))
