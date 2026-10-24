"""Bounded read-only SI1/Phase4 gap inventory; no project imports or execution."""
from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import tomllib

BASE = Path('C:/Users/NSDAA/CRYPTO')
OUT = BASE / '.cache/continuation-20261024/phase4-exit-gap-review'
OLD = BASE / '.claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI1'
CANDIDATE = OLD / 'candidate'
CEF = BASE / '.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY/source'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_bytes())
def save(name, data):
    path = OUT / name
    if path.exists():
        assert name == 'si1-preserved-files.json' and read(path) == data, name
        return sha(path)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return sha(path)
def inventory(root):
    rows = {}
    for directory, dirs, files in os.walk(root, onerror=lambda e: (_ for _ in ()).throw(e), followlinks=False):
        assert not Path(directory).is_symlink()
        for name in files:
            path = Path(directory) / name
            assert not path.is_symlink()
            rows[path.relative_to(root).as_posix()] = sha(path)
    return rows


pins = inventory(OLD)
assert len(pins) == 48, 'Preserved SI1 inventory'
adoption, verification = read(CANDIDATE / 'adoption.json'), read(CANDIDATE / 'evidence/verification.json')
assert sha(CANDIDATE / 'adoption.json') == '6b91b54e1a28930d275c10d57c64b9623b89a9cbec272bca7f3aa3e7e5e41db1'
assert sha(CANDIDATE / 'evidence/verification.json') == '91cb0f2c396e74f10c523a352710792899a0f7aab56bb9c111474cc6a7cb7efe'
for name, item in adoption['files'].items(): assert sha(CANDIDATE / 'tree' / name) == item['sha256'], name
for name, expected in adoption['evidence'].items(): assert sha(CANDIDATE / name) == expected, name
delta = [{'path': name, 'draft_sha256': sha(CANDIDATE / 'tree' / name), 'canonical_sha256': sha(BASE / name) if (BASE / name).is_file() else None, 'PR9_CEF_sha256': sha(CEF / name) if (CEF / name).is_file() else None} for name in adoption['adopt_paths']]
assert len(delta) == 15 and sum(row['canonical_sha256'] is None and row['PR9_CEF_sha256'] is None for row in delta) == 14
current = tomllib.loads((BASE / 'src/trader_safebox/data/MANIFEST.toml').read_text())
draft = tomllib.loads((CANDIDATE / 'tree/src/trader_safebox/data/MANIFEST.toml').read_text())
cm, dm = ({row['path']: row for row in data['file']} for data in (current, draft))
assert len(cm) == 20 and len(dm) == 35 and all(dm.get(name) == row for name, row in cm.items())
assert current['lock'] == draft['lock'] and len(current['lock']) == 4
si2 = BASE / '.claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI2/candidate/src/trader_safebox/data/allowlist/kraken.json'
assert sha(si2) == 'e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511'
assert read(si2)['constants']['F_V'] == '0.0010'
cef_manifest = read(CEF.parent / 'manifest.json')
wiring = 'src/trader/admin/ctl/risk_wiring.py'
assert sha(BASE / wiring) == sha(CEF / wiring) == cef_manifest['files'][wiring]
assert str(tomllib.loads((CEF / 'config/settings/defaults.export.toml').read_text())['config']['venue.kraken.fee_max_taker_bps']) == '10'
stopped = BASE / '_wf/claude-85437152/stopped-runs-20261024.txt'
assert all(f'review-{kind}:SB-SI1: NO RESULT (stopped)' in stopped.read_text() for kind in ('plan', 'tests'))
windows_rounds = []
for label in ('final-3', 'final-4'):
    path = CANDIDATE / f'evidence/mutations/{label}.json'
    item = read(path)
    assert item['counts'] == {'KILLED': 72} and item['baseline']['exit'] == item['after']['exit'] == 0
    windows_rounds.append({'path': str(path), 'sha256': sha(path), 'python': item['python'], 'saved_counts': item['counts'], 'baseline': item['baseline'], 'after': item['after']})
test_dependencies = []
for name in ('tests/safebox/frozen/test_guard_properties.py', 'tests/safebox/guard_support.py'):
    tree = ast.parse((CANDIDATE / 'tree' / name).read_bytes())
    test_dependencies.append({'path': name, 'safe_box_imports': sorted({n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith('trader_safebox')})})
inputs = ('docs/HANDOFF.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md', 'docs/evidence/phase-4/report.md', '.cache/p4-design/PLAN.md', '.cache/si-design/PLAN.md', wiring, 'tests/unit/ctl/risk_support.py', 'scripts/linux_gate.py', 'src/trader_safebox/data/MANIFEST.toml', 'tests/invariants/__init__.py', '_wf/claude-85437152/stopped-runs-20261024.txt')
input_pins = {name: sha(BASE / name) for name in inputs}
OUT.mkdir(parents=True, exist_ok=True)
preserved_sha = save('si1-preserved-files.json', pins)
preserved_normalized_sha = hashlib.sha256((OUT / 'si1-preserved-files.json').read_bytes().replace(b'\r\n', b'\n')).hexdigest()
assert preserved_normalized_sha == '848efcc084c0611df5951d4c15d2770fe56d564ecd3193822effdca232030957'
delta_sha = save('current-adoption-delta.json', {'paths': delta, 'existing20_file_rows_and4_locks_unchanged': True, 'added15_manifest_paths': sorted(set(dm) - set(cm)), 'do_not_adopt_stub': adoption['do_not_adopt'], 'real_SI2_Kraken_dependency': {'path': str(si2), 'sha256': sha(si2), 'F_V': '0.0010'}, 'frozen_test_import_dependencies': test_dependencies})
board_rows = [line for line in (BASE / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines() if line.startswith('|') and any(x in line for x in ('Linux SAFE BOX foundation', 'P4 H4 final mutation campaign', 'P4 chunk B', 'Phase 6 ChatGPT'))]
result = {
 'schema': 'phase4-exit-si1-public3-bounded-gap-inventory-v1',
 'status': 'CLOSED_READ_ONLY_INVENTORY_ADOPTION_AND_PUBLIC_SOURCE_GAPS_OPEN',
 'reviewer': 'mv14c_review', 'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'ownership': {'root_retains_claims_source_git_sync': True, 'relevant_board_rows': board_rows, 'other_active_owners_not_taken': True, 'root_new_claim_reported': '9d5c262c/7d7b9f7a exact17paths; source review/adoption follow root sync; no source writes by this inventory'},
 'source_basis': {'PR9_archive': str(CEF), 'source_head': cef_manifest['head'], 'files': len(cef_manifest['files']), 'input_pins': input_pins, 'canonical_root_does_not_include_all_PR9_KR1_config_rows': True},
 'recovery': {'canonical_SI1_initial_inventory_files': 0, 'canonical_SI1_initial_directories': 12, 'canonical_SI1_files_at_receipt': len(inventory(BASE / '.cache/si-impl/SI1')), 'walk_errors_suppressed': False, 'symlinks_followed': False, 'retained_root': str(OLD), 'candidate': str(CANDIDATE), 'preserved_files': 48, 'preserved_inventory_sha256': preserved_sha, 'adoption_sha256': sha(CANDIDATE / 'adoption.json'), 'verification_sha256': sha(CANDIDATE / 'evidence/verification.json'), 'frozen_property_sha256': '75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9', 'remote_targeted_read': {'ref': 'refs/remotes/origin/sync-state', 'observed_commit': '5acace4be7e0944c26474ec04d9c8d05f7a84bcd', 'command': 'git -c core.fsmonitor=false ls-tree -r --long refs/remotes/origin/sync-state -- cache/si-impl/SI1', 'entries': 0, 'fetch_checkout_merge_delete': False}, 'minimum_recovery': 'Root mirrors exact48 existing relative cache paths with hash proof and publishes through existing sync-state; preserve old source/evidence and refused deletions.'},
 'phase4_binding': [
  {'path': '.cache/p4-design/PLAN.md', 'lines': [1631, 1632], 'fact': 'AMD8 binds R8-R14/H1-H4/V. SI0 alone explicitly precedesR8.'},
  {'path': '.cache/p4-design/PLAN.md', 'lines': [1652, 1749, 1778], 'fact': 'Frozen FakeGuard/INDEP-02 named in tests/invariants and R11 fixtures; do not silently claim that separate named linkage established solely by adopting guard properties.'},
  {'path': '.cache/p4-design/PLAN.md', 'lines': [1785, 1793], 'fact': 'R14 exact frozen test_guard_properties.py ARM append and guard-own frozen mutation tests are explicit Phase4 dependencies; not waived by later SI task sequencing.'},
  {'path': '.cache/si-design/PLAN.md', 'lines': [1698, 1704, 1793, 1794], 'fact': 'SI1 pure kernel afterSI0/beforeSI6; source/data/frozen properties; acceptance(a)+(b), no I/O/time/external imports.'}],
 'adoption_delta': {'receipt': 'current-adoption-delta.json', 'sha256': delta_sha, 'declared15_paths': 15, 'missing14_nonmanifest_paths': 14, 'existing_manifest_reconcile_only': True, 'additional_existing_gate_file': 'scripts/linux_gate.py', 'real_Kraken_data_dependency': str(si2), 'minimum_P4_dependency': 'Retained pure9-module kernel plus data/support/exact frozen test and its ARM registration; no signing/socket/own-private-read runtime needed to make this frozen dependency available.'},
 'saved_evidence': {'draft_overlay_commit': verification['overlay']['commit'], 'draft_archive_sha256': verification['overlay']['archive_sha256'], 'focused_native': 'Saved Linux x86_64 Python3.14.8 tests/safebox421PASS on1125-file overlay; focused only, not full gate/ARM/adoption.', 'broad_native': {'passed': 1110, 'failed': 1, 'raw_verdict': 'RED', 'node': 'tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries', 'fingerprint': '035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47', 'raw_cause': 'Three pre-existing Windows vault pywintypes/win32cred/win32crypt IMP-3 missing distributions on Linux; no SI1-specific source finding in that raw log. Do not edit L6/vault or relabel broadRED as GREEN.'}, 'Windows_mutation_rounds': windows_rounds, 'mutant_runner_limit': 'run_mutations.py classifies pytest exit1 as KILLED and retains first failure summaries, not current strict native origins/JUnit cause campaign. No automatic fresh H4 credit/two-independent-reviewer claim.', 'all16_candidate_file_and_all_declared_evidence_pins_verified': True, 'both_independent_SI1_reviews': 'NO RESULT stopped at workflow lines128/129; source/test-strength approval not delivered.', 'current_adoption_full_gate_and_ARM': 'NOT DONE'},
 'review_authority': {'draft_note': 'Historically demands2reviewers from2other vendors plus ownerapproval and records an unresolved conflict.', 'plan_law': 'SI5.1 line1594 explicitly beforeGO LIVE normal leadflow; class table923 describes SAFE_BOX deployment path.', 'root_current_ruling': 'Root read readme173 and SI5.1 and classified current work as reviewable PR9 draft beforeGO LIVE under normalleadflow; main is usermerge. No future SAFE_BOX two-vendor approval claimed.', 'not_a_generic_waiver': 'Root separately notes readme783-799 cancels only original KR0 change; this inventory does not extend that cancellation.', 'routine_permission_question': 'None raised by this read-only task.'},
 'source_review_questions': [
  {'id': 'CURRENT_ABI', 'fact': 'Original purekernel/frozen imports bind all9 guard modules and current safe-box wire/codes. Original reviewers stopped; verify compatibility with current ABI instead of copying old package/root files.'},
  {'id': 'KR1_FEE_CONFIG_PIN', 'fact': 'PR9 CEF nowships venue.kraken.fee_max_taker_bps=10. SI1 old note says absent; test_guard_rules152 hardcodes10 and frozen1159 reads actual KrakenF_V but not shippedconfig value.', 'qualification': 'Current inequality holds; stale integration binding needing additive root-owned control before claiming shipped-key coverage, not demonstrated numerical bug.'},
  {'id': 'INDEP02_FIXTURE_LINK', 'fact': 'Current tests/invariants has only __init__.py andpytest.ini; __init__5-6 promises frozenFakeGuard; declared15 SI1paths do not create it.', 'qualification': 'Root maps existing proven equivalent explicitly or claims exact missing fixture dependency. No silent waiver/new implementation by this inventory.'},
  {'id': 'GR1_INTERPRETATIONS', 'fact': 'Adoption lists inverseX_pos/K rounding, ADD charging, partialcover, stale latches and perpoolcollateral interpretations; original source/oracle reviews did not finish.', 'qualification': 'Review against current GR1/AMD8/KR/FV semantics before adoption. Saved author-only goldens do not settle these questions.'}],
 'later_SI_work': {'SI2': 'Full endpoint/schema/normalization task remains separate; pureSI1 needs reviewed realKrakenF_V data and matching MANIFEST, never constants-only stub.', 'SI5': 'Socket/signing/rate runtime and published facts store later.', 'SI6': 'Own exchange reads, GuardFacts publishing, permissions, backstops, Kraken flows/fees later.', 'SI7': 'Human ceilings/portal persistence later.', 'SI9': 'Container/router switch-over/secret migration later. No live readiness/deploy implied.'},
 'production_facts': [
  {'name': 'rolling24hquotevolume', 'path': wiring, 'lines': [185, 188, 237], 'actual': 'MarketQuote.volume=None', 'needed': 'Real rolling24h quote volume with correct contract/currency unit and original observation age; not preset/candle substitute.'},
  {'name': 'lasttradeprice', 'path': wiring, 'lines': [231, 232], 'actual': 'last_price=None and timestampNone', 'needed': 'Actual lasttraded price/age, not bid/ask/mid/mark donation.'},
  {'name': 'independentfundingpair', 'path': wiring, 'lines': [218, 242, 244], 'actual': 'Current mark funding_rate exists but funding(key)=None', 'needed': 'Independent predicted and lastsettled rates/time; no duplication of one rate.'}],
 'public_boundary': {'canonical_and_PR9_wiring_bytes_equal': True, 'failclosed_current': True, 'positive_fixture': 'MeasuredScenarioInputs risk_support198-238 explicitly supplies all3 measured facts; proves native calculation with offline inputs, not production availability.', 'existing_focused_R12_299': 'Retained unchanged; no repeat here.', 'Phase4_user_check': 'PLAN1202-1205 actual public no-key riskcheck+limits and measured requestweight areOPEN. report75-83/112-116 correctly reports missingfacts.', 'weight': 'Saved scenario178 is not measured production<40 proof. Below40 is expected engineering target in plan, not authority to raise productbudgets or invent PASS.', 'minimum_fix': 'Root claims exact public projection/source seams, reuses native hub/clock/publictransport and reviewed readers, adds missing real observations/ages and only necessary approved public scope mappings; preserve R12 no-vault/signing/read_adapter direct calls and cold closure. Focus changed controls, then actual planned public commands once with honest result/weight.'},
 'minimal_reuse_order': ['Recover/hash/publish48 existing SI1 artifacts; no deletion or second active project.', 'Root exact17-path claim/sync and independent original purekernel/currentABI/frozen-oracle review; retain saved421 and Windows72 as bounded history.', 'Reconcile MANIFEST additively preserving20existing rows/4locks/kinds and realSI2Kraken row; preserve frozen75f67054 existing nodes, add current config integration control separately under root scope.', 'Append exact required guard ARM path, then justified affected/current gate(a)+(b) and native mutation requirements; no unchanged Phase4 campaign replay.', 'Separately implement real3public observations and perform planned no-key commands/weight; then assemble finalH4/Vtwice/sametree/ARM/thorough/scope/exit evidence.'],
 'activity': {'project_imports': 0, 'tests': 0, 'mutant_executions': 0, 'Docker': 0, 'tracked_source_docs_git_mutations': 0, 'public_research': 0, 'acceptance_credit': 0},
 'latest_root_checkpoint': {'status': 'REVIEW_BRANCH_DRAFT_APPLIED_NOT_ACCEPTED', 'receipt': '.cache/continuation-20261024/phase4-guard-dependency/review-draft-adoption.json', 'receipt_sha256': sha(BASE / '.cache/continuation-20261024/phase4-guard-dependency/review-draft-adoption.json'), 'reported_claim': '9d5c262c/7d7b9f7a; normal sync before edits', 'canonical48_cache_restored': True, 'draft_source17_paths_on_PR9_review_worktree': True, 'frozen75f67054_unchanged': True, 'source_review_and_native_acceptance': 'PENDING; next disjoint read-only task phase4-guard-dependency/source-review/'},
 'phase4_closed': False, 'SI1_accepted': False, 'three_production_observations_available': False,
}
assert inventory(OLD) == pins, 'Original SI1 bytes unchanged'
result['recovery']['preserved_inventory_normalized_LF_sha256'] = preserved_normalized_sha
integration_pin = BASE / '.cache/continuation-20261024/phase4-guard-dependency/config-integration-pin.json'
result['latest_root_checkpoint']['config_integration'] = {'receipt': str(integration_pin), 'sha256': sha(integration_pin), 'status': read(integration_pin)['status'], 'additive_nonfrozen_test_only': True, 'current_config_binding_source_review_pending': True}
result['source_review_questions'][1]['qualification'] += ' Root has now added the separate nonfrozen shipped-config control in reviewtree; source review and native execution pending.'
result_sha = save('result.json', result)
final_sha = save('finalization.json', {'status': result['status'], 'result_sha256': result_sha, 'si1_preserved_files_sha256': preserved_sha, 'adoption_delta_sha256': delta_sha, 'tests_and_tracked_edits': 0, 'phase_acceptance': False})
print(json.dumps({'status': result['status'], 'result_sha256': result_sha, 'finalization_sha256': final_sha, 'preserved48_sha256': preserved_sha, 'delta_sha256': delta_sha}))
