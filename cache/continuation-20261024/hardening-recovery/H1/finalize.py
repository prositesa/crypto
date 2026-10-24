"""Close H1 saved-evidence union and exact source identity; runs no checks."""
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-p4-hardening'
OUT=Path(__file__).resolve().parent
baseline=json.loads((OUT/'baseline-unsandboxed/result.json').read_text(encoding='utf-8'))
full=json.loads((OUT/'final-windows/result.json').read_text(encoding='utf-8'))
clean=json.loads((OUT/'static-cleanup/result.json').read_text(encoding='utf-8'))
test='tests/unit/risk/test_hardening_bypass.py'
full_prod={p:h for p,h in full['source_pins_after'].items() if p!=test}
clean_prod={p:h for p,h in clean['source_pins'].items() if p!=test}
assert full_prod==clean_prod
current_prod={p:hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in clean_prod}
assert current_prod==clean_prod
assert hashlib.sha256((WT/test).read_bytes()).hexdigest()==clean['owned_file_pins'][test]
assert baseline['passed']==44 and baseline['assertion_failures_only']==15 and baseline['errors']==0
assert full['passed']==64 and full['failures']==0 and full['errors']==0
assert clean['status']=='FOCUSED_GREEN' and clean['targeted_case_count']==20
assert all(not x['failed'] and not x['error'] and not x['skipped'] for x in clean['cases'])
report={'status':'H1_FOCUSED_GREEN_FULL_LINUX_PENDING','base_claim_commit':'f6424c666da69ef8b39bfb40fa7799dfc5b1d755',
        'baseline':{'passed':44,'failed_actual_assertions':15,'errors':0,'source_pins_unchanged':True,
                    'evidence':'baseline-unsandboxed/result.json','original_sandbox':'baseline-sandbox/result.json:INFRA_TIMEOUT, zero completed-case credit'},
        'retained_source':'Original Claude hard/base vs hard/H1/tree; risk_state exact saved candidate; test originally copied byte-exact SHAabb5ca6214aae16cb50b496df338b3f43fc5af5f027715421ab0fb0f307542a7',
        'owned_scope':['src/trader_domain/risk_state.py',test],
        'owned_change':'Previous-UTC-day restore stays UNRESTORED until existing establish_restored receives current-day history; no new ledger/day value, no native authority changes.',
        'shared_change_owner':'Root owns all evaluate/verify pending-leg guards and PUBLIC rank preservation; H2 owns separate arithmetic work.',
        'functional_union':{'distinct_passed':64,'failed':0,'errors':0,'evidence':'final-windows/result.json',
                            'composition':'59 retained H1 cases plus5 existing restore compatibility cases'},
        'test_cleanup':{'targeted_cases_passed':20,'counted_as_additional_unique_cases':0,
                        'all34_functions_and_parametrize_ids_preserved':True,
                        'assertion_thresholds_and_meaning_preserved':True,
                        'mapping':'static-cleanup/equivalence-and-selection.json'},
        'static_checks':'Ruff,format,mypy strict PASS on owned2 files; original static failures preserved.',
        'identity':{'production_files':len(clean_prod),'64pass_production_pins_equal_cleanup_and_current':True,
                    'owned_file_pins':clean['owned_file_pins'],'production_snapshot_pins':clean_prod},
        'future_source_changes':'Any subsequent H2 pool-cash fix creates a new dependency snapshot; this64-case evidence belongs to the recorded pins and does not assert its later bytes were tested.',
        'acceptance':'Full Linux gate and independent final review remain parent-coordinated; no phase acceptance, git,HANDOFF or shared source edits by H1 owner.'}
(OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'production_files':len(clean_prod),'functional_distinct_passed':64,
                  'cleanup_targeted_passed':20,'current_identity_matches':True,'result':str(OUT/'result.json')}))
