from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[3]
review = root / '.cache/p4-impl/R9'
if '--memory' in sys.argv:
    memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
    latest = '''LATEST 2026-10-19 (ACTIVE sequential R9 continuation): original win-naji/main,
same Codex session 01a152f4-fc87-7002-8889-bb65035d810f/shared memory.
R8 native Docker GREEN reused. R9 source checkpoint c997e462 is on GitHub.
Full Docker P4-R9/run-0001 finished RED: each leg21509passed/6failed/3collect/
115skipped. New findings: decimal_key8args, formatting, four VEN-1 branches.
Mutation run-0002 completed142:86killed/55survived/1infra (M02-051 hang),
byte-exact restoration/canonical unchanged. No R9 acceptance; both receipts kept.
Freeze released: reviewed lint/venue fixes and separate boundary/guard/budget
tests are being applied and checked. Next: update selectors/proofs, pin new
snapshot, rerun residual mutants and full Docker. Read HANDOFF/verification.json.
R10 debt proved through virtual PaperAccount producer: own persisted latches/
drawdown rest need virtual gates; regression-only cache patch saved for R10.
Code is main, THIS memory/evidence is sync-state; unfinished edits in sync-wip.
Router auto_deploy=false until user explicitly says home/connected. No deployment
or live activation. SI1 virtual settlement and R11 integration debts remain explicit.

'''
    path = memory / 'MEMORY.md'
    text = path.read_text(encoding='utf-8')
    start = text.index('LATEST 2026-10-19 (ACTIVE sequential R9 continuation):')
    end = text.index('Shared by Claude, Codex and Gemini', start)
    path.write_text(text[:start] + latest + text[end:], encoding='utf-8', newline='\n')
    path = memory / 'project_ai-trader-desktop.md'
    text = path.read_text(encoding='utf-8')
    marker = '## Current R9 verification checkpoint (2026-10-19, Codex win-naji)\n'
    block = marker + latest + '\n'
    if marker in text:
        start = text.index(marker)
        end = text.find('\n## ', start + len(marker))
        text = text[:start] + block + (text[end:] if end >= 0 else '')
    else:
        # Preserve the existing front matter and all historical notes.
        index = text.find('\n---', 4) if text.startswith('---\n') else -1
        insert = text.find('\n', index + 1) + 1 if index >= 0 else 0
        text = text[:insert] + '\n' + block + text[insert:]
    path.write_text(text, encoding='utf-8', newline='\n')
    print('Updated the two existing shared memory files in place')
else:
    path = review / 'verification.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    result = json.loads((review / 'mutations/run-0002/results.json').read_text(encoding='utf-8'))
    gate = json.loads((root / '.cache/linux-gate/P4-R9/run-0001/summary.json').read_text(encoding='utf-8'))
    data['authoritative_gate'] = {'status':'RED','run':'.cache/linux-gate/P4-R9/run-0001',
        'head':gate['head'],'counts':gate['counts'],'findings':gate['findings']}
    data['mutations'] = {'status':'NEEDS_REVIEW','run':'.cache/p4-impl/R9/mutations/run-0002',
        'unique_bundles':142,'acceptance_complete':False,'summary':result['summary'],
        'snapshot_sources_restored':result['snapshot_sources_restored'],
        'canonical_sources_unchanged_during_run':result['canonical_sources_unchanged_during_run'],
        'non_killed':[item['id'] for item in result['results'] if item['status'] != 'killed']}
    data['current_delta'] = 'Both frozen verifications finished. Reviewed lint/architecture fixes and strengthening tests now being applied; full RED retained.'
    data['next_step'] = 'Validate applied fixes/tests; update selectors/equivalence proofs; pin NEW mutation snapshot, rerun residuals and authoritative full Docker. Never alter ledger/scanners/product bounds to pass.'
    data['config_fix_checks'] = {'lint_types':'PASS','pytest_passed':1113,
        'initial_temp_setup_errors':3,'retried_only_errors_passed':3,
        'junit':['lint-fix-regression.xml','lint-fix-temp-retry.xml']}
    data['r10_debt'] = 'Own virtual persisted daily/total/fast latches and future drawdown rest are not enforced by the R9 open-gate seam. Producer-based regression-only paper-virtual-guard-gates.patch is unapplied for R10.'
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print('Updated existing R9 verification checkpoint')
