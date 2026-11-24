"""Publish exact current source review and Root's existing run ownership."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
COORD = ROOT / '.cache/market-data-recorder-20261124'
HEAD = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('source_run_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('source_run_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
review_path = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
review = json.loads(review_path.read_text(encoding='utf-8'))
assert review['head'] == HEAD and not review['findings']
assert hashlib.sha256(review_path.read_bytes()).hexdigest() == 'fc2a6b26b24e4d4436f88f79f74161df8ec13b4d27986fca2fb1b743cefaac68'
pg = json.loads((CANON / '.cache/integration/p5-system-source-reuse-20261124/PG-P5-SOURCE-ec2d3c/result.json').read_text(encoding='utf-8'))
assert pg['head'] == HEAD and pg['exit'] == 0
label = 'DIAG-P5-SOURCE-ec2d3c-CONTROLS'
receipt = json.loads((CANON / '.cache/integration/receipts' / (label + '.json')).read_text(encoding='utf-8'))
assert receipt['before']['head'] == HEAD and receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
note = ('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Root owns actual runtime checks on '
    'reviewed source ec2d3cea04 (product 0959cfda, docs release 3b91ef01). Same independent review '
    'CLOSED0 fc2a6b26; full official static GREEN0 B15/Aempty, archive 108ab69f. Two Store files '
    'reuse validated source DATA only after the same Writer confirmed FULL and unchanged original '
    'post-sync/current financial coordinates; original fallback and all real safety remain. '
    'Two leased control files are released to Root. New behavioral controls register only their '
    'functional gate waits at 30000ms through actual audited configuration history; their explicit '
    'canonical byte oracle runs INSIDE the functional Writer job, so they are not performance evidence. '
    'Original timed consumer and product 5s/6s remain unchanged. Root started frozen Linux x86 '
    + label + '; actual result pending. Next: preserve terminal controls, then original consumer '
    'x86 and P5 test3 with actual router load against exact7e before archives 10c2c5c1/15e38339. '
    'Current import contracts 32 kept/0 broken and qualifying A23 are reused; no replay. '
    'Source remains separate from Root carrier until ordinary verified integration. All18 exits, '
    'whole affected gates, PAPER cover/emergency/FULL money, mutations, final merge/release/deploy OPEN.\n\n')
checkpoint = ('Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. '
    'Root carrier source7e has full static GREEN B67/A66 (6613aea7), combined source review '
    'CLOSED0 (607f7db5), actual Linux import contracts32 kept/0 broken (d97480f7), and '
    'qualifying architecture A23 (ffc7470b); these bounded results remain reusable. '
    'Original exact7e before baselines failed on x86 (10c2c5c1) and native test3 (15e38339), '
    'with clean owned cleanup and12 actual router-load samples. Native initial SYSTEM TX2 '
    'exhausted the original6s; source capture ran twice per job. Separate sourceec2d3cea '
    '(product0959cfda) implements bounded same-Writer own-FULL source DATA reuse while preserving '
    'original post-sync/new-row verification, fallback, real safety and product5s/6s. '
    'Its exact full static B15/Aempty is GREEN (108ab69f) and same independent source review '
    'CLOSED0 (fc2a6b26). Root owns the frozen changed behavioral controls now running; their '
    'registered functional waits and in-job byte oracle are excluded from performance evidence. '
    'Original-consumer after measurement x86/native with load, whole required gates, mutations, '
    'final integration/review/verified merge/release/deployment and delegated closure approval remain OPEN.')
terminal = '--terminal' in sys.argv
if terminal:
    area = CANON / '.cache/integration/p5-continuity-20261124/writer-cost-baseline'
    archives = {'CONTROLS':'7cdf7e626d21c317680fc03675bcc40a770f6360701f50efa2c5f2dd32cd892c', 'B':'4b2a5b9d2a88f76dc70ef53eb4ab337c2534cb26df11340eb7e18b2904239d7d', 'NB':'08d990a4c455e48ddbfab79c00d89b6e103748dc0b25a8dd2ad64a8cc0613ed4'}
    for suffix, digest in archives.items():
        target = area / ('DIAG-P5-SOURCE-ec2d3c-' + suffix)
        assert json.loads((target / 'archive.json').read_text())['sha256'] == digest
        assert json.loads((target / 'cleanup.json').read_text())['removed']
    measured = json.loads((area / 'DIAG-P5-SOURCE-ec2d3c-NB/after-measured.json').read_text())
    assert [j['spans']['journal_capture_source']['completed'] for j in measured['jobs']] == [1, 1]
    loads = CANON / '.cache/integration/p5-continuity-20261124/native-load-observations/DIAG-P5-SOURCE-ec2d3c-NB'
    snapshots = [json.loads(p.read_text()) for p in sorted(loads.glob('[0-9][0-9][0-9]-*.json'))]
    assert len(snapshots) == 18 and all(s['exit'] == 0 for s in snapshots)
    note = ('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Root source ec2d3cea04/product0959 '
        'remains separate from carrier7e; full static GREEN B15/Aempty108ab69f and same source C0fc2a6b26. '
        'Actual changed controls terminal5PASS/1FAIL52.72s, archive7cdf7e62: all three genuine '
        'none/foreign-commit/own-rollback controls pass, while SYSTEM post-FULL error control is '
        'masked by admission.close refusing the intentionally retired runtime. Body outcome is '
        'not yet proven; no suppression or cleanup success inferred. Source owner may add ONLY '
        'the reviewed one-test first-error diagnostic39b62265 on its branch, keeping all original '
        'assertions/calls/product bytes; Root will run one changed case after static/direct review. '
        'Original after consumer terminalRED x86 30.80s/archive4b2a5b9d and native84.79s/archive08d990a4; '
        'all clean/official owned cleanup/frozen removed,18 actual readonly load samples. '
        'Native SYSTEM capture count fell2to1, CPU~251ms each; Writer body CPU2151/1999ms, '
        'retained2859/2646ms. Original initial SYSTEM TX2 timeout no longer occurred in this run; '
        'entry now outwardly refuses NTC.STALE_MARKET_DATA before first fill. Which plan predicate '
        'refused is unmeasured; do not infer an aged market snapshot from the generic code. '
        'X86 still owes durable cover-or-flat within original5s; protection TX1/TX2 body879/958ms '
        'with consume403/443ms, capture1 each. Spans are inclusive/nonadditive and observer overhead '
        'NOT_ISOLATED; no causal load attribution. All18/whole gates/mutations/final merge/release/deploy OPEN.\n\n')
    checkpoint = ('Current checkpoint (2026-11-24): Phase5 OPEN; all18 exits unaccepted. '
        'Carrier7e full static B67/A66 GREEN6613, source C0607f, actual import contracts32/0d974 '
        'and qualifying A23ffc747 remain reusable. Separate sourceec2d/product0959 static B15/Aempty '
        'GREEN108ab69f and same source review C0fc2a6b26. Actual changed controls5PASS/1FAIL '
        '52.72s/archive7cdf7e62: reuse/foreigncommit/ownrollback pass; injected SYSTEM failure '
        'test cleanup masks body status with PAPER_RUNTIME_LIFETIME_CHANGED, so one bounded '
        'first-error diagnostic is next. Original after consumer remains RED: x8630.80s/4b2a5b9d '
        'still owes verified cover-or-flat under5s; native84.79s/08d990a4 now outwardly refuses '
        'NTC.STALE_MARKET_DATA before first fill, after completing the previously timing-out '
        'initial SYSTEM TX2. Native captures1 each instead of2, Writer CPU2151/1999ms; specific '
        'plan refusal predicate and further consume cost remain to measure.18 readonly load '
        'samples, clean unchanged sources and all owned runner/frozen cleanup verified. '
        'No deadline, freshness, money, race or assertion relaxation. Full required Linux/native '
        'gates, mutations, final integrated review/verified merge/release/deployment and all18 OPEN.')

def update(repo):
    path = repo / 'docs/HANDOFF.md'
    before = path.read_bytes()
    text = before.decode('utf-8')
    obsolete = ('- **P5-CURRENT7E-BEFORE-TERMINAL-', '- **P5-CURRENT7E-FULL-STATIC-', '- **P5-CURRENT-CYCLE-AND-INITIAL-OBSERVER-UNION-')
    text = ''.join(line for line in text.splitlines(keepends=True) if not line.startswith(obsolete))
    if terminal:
        text = ''.join(line for line in text.splitlines(keepends=True) if not line.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-'))
    assert '**P5-SYSTEM-SOURCE-REUSE-CURRENT-' not in text
    text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
    rows = text.splitlines(keepends=True)
    indices = [i for i, row in enumerate(rows) if row.startswith('| P5-FILL-PROTECTION-20261124 |')]
    assert len(indices) == 1
    rows[indices[0]] = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Separate reviewed source ec2d3c/product0959, full static0 B15/Aempty 108ab69f and C0 fc2a6b26. Frozen changed controls ec2d3c-CONTROLS running; original5s6s retained. Next original consumer x86/test3 plus load, actual causal controls, then ordinary integration/full gates. Before7e RED10c2/15e3 retained. All18 OPEN. |\n'
    if terminal:
        rows[indices[0]] = '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | ec2d controls5PASS/1FAIL7cdf: three reuse/race controls pass, injected-error cleanup masks primary. One-test scalar first-error probe owner p5_system_source_reuse authorized39b62265. Original after x86 RED4b2a/cover debt; native RED08d9/outward STALE_MARKET_DATA after initialTX2, specific plan predicate unmeasured. Captures2to1,18 load samples, clean/ownedcleanup. All18/full gates/merge/release/deploy OPEN. |\n'
        for i, row in enumerate(rows):
            if row.startswith('- **Current P5 source:**'):
                rows[i] = '- **Current P5 source:** Carrier7e remains unchanged; separate ec2d/product0959 is source-reviewed/static GREEN. Actual after controls5PASS1FAIL, x86 cover debt and native outward STALE_MARKET_DATA remain RED; all three archives and official owned cleanup complete. No Root runtime job active. Error-control one-test diagnostic successor in progress; exact further plan/consume cause measurement next. All18/full gates/mutations/final merge/release/deploy OPEN.\n'
            if row.startswith('| Phase5 full closure |'):
                rows[i] = '| Phase5 full closure | Root Codex01a20925 / win-naji | Current carrier7e, separate ec2d source-reviewed/static GREEN. Actual after controls5PASS1FAIL/7cdf, x86 cover debt4b2a, native plan refusal08d9; clean owned cleanup and18 load samples. One-test first-error probe and measured next plan/consume cause pending; all18 and full acceptance/release/deploy OPEN. |\n'
    assert path.read_bytes() == before
    path.write_text(''.join(rows), encoding='utf-8', newline='\n')
    if terminal:
        path = repo / 'docs/spec/mistakes-ledger.md'
        before = path.read_bytes()
        entry = ('\n\n### P5-DIAGNOSTIC-REPORT-PYTEST-PROGRESS-20261124\n\n'
            'The cache-only after-measurement extractor initially required the JSON report marker at column0; '
            'actual pytest progress prefixed it with F, so parsing refused before writing a new measured result. '
            'The corrected extractor partitions the exact marker only after verifying a progress-only prefix, '
            'then requires exactly one strict JSON payload and reads the actual retained_budget_jobs contract. '
            'No runtime was repeated, test result altered or absent job treated as zero cost. Original stdout '
            'and the initial refusal stay preserved; canonical after-measured.json now contains actual observed jobs.\n')
        assert '### P5-DIAGNOSTIC-REPORT-PYTEST-PROGRESS-20261124' not in before.decode('utf-8')
        assert path.read_bytes() == before
        path.write_bytes(before + entry.encode('utf-8'))
    path = repo / 'docs/evidence/phase-5/report.md'
    before = path.read_bytes()
    rows = before.decode('utf-8').splitlines(keepends=True)
    indices = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
    assert len(indices) == 1
    rows[indices[0]] = checkpoint + '\n'
    assert path.read_bytes() == before
    path.write_text(''.join(rows), encoding='utf-8', newline='\n')

assert not g.git(ROOT, 'status', '--porcelain')
before = g.git(ROOT, 'rev-parse', 'HEAD')
update(ROOT)
files = ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'] + (['docs/spec/mistakes-ledger.md'] if terminal else [])
c.pipeline(ROOT, 'docs: record actual source reuse diagnostics and remaining phase debt' if terminal else 'docs: record reviewed source reuse and current Linux controls', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
root_head = g.git(ROOT, 'rev-parse', 'HEAD')
assert not g.git(COORD, 'status', '--porcelain')
g.git(COORD, 'fetch', 'origin', 'main')
g.git(COORD, 'merge', '--ff-only', 'origin/main')
before = g.git(COORD, 'rev-parse', 'HEAD')
update(COORD)
c.pipeline(COORD, 'docs: share actual P5 diagnostic results and remaining blockers' if terminal else 'docs: share P5 source reuse delivery and actual control run', files, 'HEAD:main', g.runner, expected_head=before)
main = g.git(COORD, 'rev-parse', 'HEAD')
path = CANON / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(path.read_text(encoding='utf-8'))
value.update(p5_root_head=root_head, main_pointer_head=main, p5_source_reuse={'owner':'Root', 'source_head':HEAD, 'product_head':'0959cfdaa493e63b5fed248ef076b3b6b8840f4c', 'status':'SOURCE_REVIEW_AND_STATIC_GREEN_RUNTIME_PENDING', 'review_sha256':'fc2a6b26b24e4d4436f88f79f74161df8ec13b4d27986fca2fb1b743cefaac68', 'controls_label':label, 'implemented':True, 'integrated_into_root_carrier':False}, next='Preserve ec2d functional controls terminal, then original x86/native consumer with actual router load; all18/full gates/mutations/merge/release/deploy remain OPEN.', phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
if terminal:
    value['p5_source_reuse'].update(status='ACTUAL_CONTROLS_5PASS_1FAIL_ORIGINAL_CONSUMER_RED_BOTH', controls_archive=archives['CONTROLS'], x86_archive=archives['B'], native_archive=archives['NB'], actual_load_samples=18, all_owned_cleanup=True)
    value.update(root_active_diagnostic=None, p5_current_block='X86 verified cover-or-flat owed under5s; native generic plan STALE_MARKET_DATA beforefill after initialTX2. Errorcontrol cleanup masks body. Specific plan/consume cause pending measurement.', p5_financial_review='Exactec2 SAME source C0fc2a6b26; source only, original runtime diagnostics RED', next='Run one source-error primary-preservation test-only successor; measure exact plan refusal and deeper consume before any next product repair; all18/full gates/mutations/merge/release/deploy OPEN.')
path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
for name in ('configure_source_reuse_ec2d_runs.py', 'record_source_reuse_review_and_control_run.py'):
    (CANON / '.cache/p5-closure-20261123' / name).write_bytes((ROOT / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps({'root_head':root_head, 'main_pointer':main, 'source_head':HEAD, 'controls':label, 'phase_acceptance':False}))
