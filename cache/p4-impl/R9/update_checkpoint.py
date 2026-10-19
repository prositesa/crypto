from pathlib import Path
import json
import sys
import hashlib

root = Path(__file__).resolve().parents[3]
review = root / '.cache/p4-impl/R9'
if '--memory' in sys.argv:
    memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
    latest = '''LATEST 2026-10-19 (R9 COMPLETE; sequential R10 continuation): original win-naji/main,
same Codex session 01a152f4-fc87-7002-8889-bb65035d810f/shared memory.
R8 native Docker GREEN reused. R9 source checkpoint0e51dc8c is confirmed on GitHub.
Full Docker P4-R9/run-0002 is GREEN on0e51dc8c: each leg21636passed/5 ledger
failures/3 ledger collection errors/115 ledger skips, no new findings.
Linux ALL142 run-0002 FINISHED:130 genuine assertion kills,12 mathematically
reviewed equivalents with ZERO kill credit. All baselines/runtime/locks/installed
pins/gate500/import/inventory/restore proofs pass; Linux review5619checks PASS.
Root acceptance-review.json ACCEPTED, no failed checks, independent review saved.
R9 source freeze released after preservation. Native129/13 selector gap atM035
is retained honestly; identical M035 killed in Linux by its existing impact test.
Prior Docker RED/native failures/Linux adapter INFRA receipts all retained.
ACTIVE NEXT: R10 raw gates, source-aware virtual guard, determinism/P3/P7/P8,
replay and independent gate verification. Same chunk-B claim, no new lane/memory.
R10 maps/design/test-plan are in .cache/p4-impl/R10; read before implementation.
R10 debt proved through virtual PaperAccount producer: own persisted latches/
drawdown rest need virtual gates; regression-only cache patch saved for R10.
Code is main, THIS memory/evidence is sync-state; unfinished edits in sync-wip.
Router auto_deploy=false until user explicitly says home/connected. No deployment
or live activation. SI1 virtual settlement and R11 integration debts remain explicit.

'''
    path = memory / 'MEMORY.md'
    text = path.read_text(encoding='utf-8')
    start = text.index('LATEST 2026-10-19 (')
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
    accepted_path = review / 'acceptance-review.json'
    if accepted_path.is_file():
        accepted = json.loads(accepted_path.read_text(encoding='utf-8'))
        if accepted['status'] == 'ACCEPTED':
            linux_review = json.loads((review / 'linux-mutation-review.json').read_text(encoding='utf-8'))
            data.update(status='DONE', complete=True, not_done=[], source_frozen=False,
                next_task='P4-R10', next_step='Continue R10 raw gates/source-aware virtual guard/determinism/P3-P7-P8/replay and independent verification in the same claim. Read existing R10 cache maps; do not repeat R8/R9 GREEN receipts.')
            data['acceptance_review'] = {'path':'.cache/p4-impl/R9/acceptance-review.json',
                'sha256':hashlib.sha256(accepted_path.read_bytes()).hexdigest(),
                'status':'ACCEPTED','failed_checks':[],'scope':'R9 only; chunk B/Phase4/project incomplete'}
            data['linux_mutations'].update(status='ACCEPTED',acceptance_complete=True,
                summary=linux_review['mutation_summary'],equivalents_credited_as_kills=0,
                review_checks=len(linux_review['checks']))
            data['current_delta'] = 'R9 COMPLETE at0e51dc8c: full Docker GREEN21636/leg and reviewed Linux142=130 genuine kills+12 proved equivalents, no kill credit. All original failed/RED/INFRA/native selector-gap receipts preserved. Source freeze released; next same task R10.'
            data['mutations']['scope'] = 'Historical NATIVE Windows focused evidence only; do not rewrite129/13. Final accepted Linux evidence is separately pinned.'
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print('Updated existing R9 verification checkpoint')
