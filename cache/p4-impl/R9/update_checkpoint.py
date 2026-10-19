from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[3]
review = root / '.cache/p4-impl/R9'
if '--memory' in sys.argv:
    memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
    latest = '''LATEST 2026-10-19 (ACTIVE sequential R9 continuation): original win-naji/main,
same Codex session 01a152f4-fc87-7002-8889-bb65035d810f/shared memory.
R8 native Docker GREEN reused. R9 source checkpoint0e51dc8c is confirmed on GitHub.
Full Docker P4-R9/run-0001 finished RED: each leg21509passed/6failed/3collect/
115skipped. New findings: decimal_key8args, formatting, four VEN-1 branches.
Mutation run-0002 completed142:86killed/55survived/1infra (M02-051 hang),
byte-exact restoration/canonical unchanged. No R9 acceptance; both receipts kept.
Reviewed lint/enum fixes and126 new boundary/guard/budget/final-control cases
are applied and pass focused pytest/Ruff/strict mypy. Global Ruff/format pass.
Full Docker P4-R9/run-0002 is GREEN on0e51dc8c: each leg21636passed/5 ledger
failures/3 ledger collection errors/115 ledger skips, no new findings. Source/tests
remain FROZEN for Linux mutations. Native run-0003 FINISHED ALL142 after selector
updates,129kills/13survivors; no anchor gaps. Read HANDOFF/verification.json;
no R9 acceptance. Twelve comparisons have reviewed equivalence proofs and are
still executed; never credit equivalent survivors as assertion kills. PLAN340
requires Linux-native mutation legB: Windows runs are focused evidence only.
RUNNING Linux ALL142: .cache/p4-impl/R9/linux-mutations/run-0002, session78403,
bundle-0003. Linuxrun1 is INFRA before any baseline/mutation: original runner
loaded from shallow /harness failed its parents[3] import; fixed by copying the
UNCHANGED runner to its original depth in private /work. Priorreceipt preserved.
bundle-0002 was separately prepared but NEVER launched. Fixed
catalogue7dbb77d3... changes only M035's missing existing impact-test selector.
Native run0003 finished129kills/13survivors (12proofs+M035selectiongap), restored
and canonical unchanged. Linux must prove130genuinekills+12explicit equivalents,
runtime/locks/profile/restoration; driver completion alone is not acceptance.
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
    prior_gate = {'status':'RED','run':'.cache/linux-gate/P4-R9/run-0001',
        'head':gate['head'],'counts':gate['counts'],'findings':gate['findings']}
    data['authoritative_gate_history'] = [prior_gate]
    latest_gate = json.loads((root / '.cache/linux-gate/P4-R9/run-0002/summary.json').read_text(encoding='utf-8'))
    data['authoritative_gate'] = {'status':latest_gate['verdict'],'run':'.cache/linux-gate/P4-R9/run-0002',
        'head':latest_gate['head'],'counts':latest_gate['counts'],'findings':latest_gate['findings']}
    prior_mutations = {'status':'NEEDS_REVIEW','run':'.cache/p4-impl/R9/mutations/run-0002',
        'unique_bundles':142,'acceptance_complete':False,'summary':result['summary'],
        'snapshot_sources_restored':result['snapshot_sources_restored'],
        'canonical_sources_unchanged_during_run':result['canonical_sources_unchanged_during_run'],
        'non_killed':[item['id'] for item in result['results'] if item['status'] != 'killed']}
    data['mutation_history'] = [prior_mutations]
    current = json.loads((review / 'mutations/run-0003/results.json').read_text(encoding='utf-8'))
    data['mutations'] = {'status':current['status'],'run':'.cache/p4-impl/R9/mutations/run-0003',
        'unique_bundles':142,'acceptance_complete':False,'shell_session':35988,
        'selection':'ALL142; same literal edits/IDs, new base snapshot after enum fix and126 new cases',
        'observed_done':len(current['results']),
        'equivalence_proofs':['mutation-equivalences.json','guard-mutation-equivalences.json']}
    data['mutations']['scope'] = 'NATIVE Windows focused evidence only. PLAN340 Linux-native mutation leg B remains mandatory; cache driver being prepared. Do not close R9 from native runs plus full gate alone.'
    data['mutations']['selector_gap'] = 'Run0003 M02-035 unexpectedly survived after narrowing selectors; original run0002 killed it. Restore the existing measured-impact test selector in NEW Linux catalogue, preserve old receipt.'
    data['mutations']['summary'] = current.get('summary')
    data['linux_mutation_history'] = [{'status':'INFRA_BEFORE_TESTS','run':'.cache/p4-impl/R9/linux-mutations/run-0001',
        'baseline_count':0,'mutation_count':0,'reason':'Runner imported from shallow /harness hit parents[3] IndexError; fixed by unchanged runner at its original depth in private /work. Canonical unchanged; all prior receipt/bundle bytes preserved.'}]
    data['linux_mutations'] = {'status':'RUNNING','run':'.cache/p4-impl/R9/linux-mutations/run-0002',
        'shell_session':78403,'bundle':'.cache/p4-impl/R9/linux-mutation-bundles/bundle-0003',
        'catalogue_sha256':'7dbb77d3c3e3dec2f131cf2a54e357b1fa90119fea6faa206a0719e3d39d7793',
        'selection':'ALL142 exact IDs/edits/hash bundles; only M035 selector corrected versus native3',
        'image_id':'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
        'settings':'Linux Python3.14.8; offline pinned locks; leg B hashseed1/LC_ALL=C; actual Hypothesisgate500; uid1000/networknone',
        'acceptance_complete':False}
    data['current_delta'] = 'Full Docker run0002 GREEN at0e51dc8c,21636passes/leg and ledger-exact. First RED retained. Linux ALL142 mutationrun0002 is running; production/tests frozen. Native3 is focused evidence only.'
    data['next_step'] = 'Wait for existing Linux142 mutationrun0002, review every result/runtime/hash/restoration/proof, combine with existing Docker GREEN before R9 acceptance. Reuse full gate; then update claim/commit/sync and continue R10. Never alter ledger/scanners/product bounds to pass.'
    data['integration_checkpoint'] = '0e51dc8c'
    data['new_test_cases'] = {'budget_controls':43,'final_controls':9,'boundaries':39,'mutation_guards':35,
        'total':126,'native_checks':'focused pytest/Ruff/strict mypy PASS; global Ruff/format PASS',
        'architecture_note':'VEN-1 real-tree check PASS; one unrelated native Windows fcntl import failure retained'}
    data['config_fix_checks'] = {'lint_types':'PASS','pytest_passed':1113,
        'initial_temp_setup_errors':3,'retried_only_errors_passed':3,
        'junit':['lint-fix-regression.xml','lint-fix-temp-retry.xml']}
    data['r10_debt'] = 'Own virtual persisted daily/total/fast latches and future drawdown rest are not enforced by the R9 open-gate seam. Producer-based regression-only paper-virtual-guard-gates.patch is unapplied for R10.'
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print('Updated existing R9 verification checkpoint')
