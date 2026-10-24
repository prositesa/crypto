"""Targeted read-only continuation inventory; no project imports or tests."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


draft_paths = [
    'src/trader/config/keys.py', 'src/trader_domain/brain_cli.py',
    'src/trader_domain/brain_specs.py', 'tests/unit/brain/test_specs.py',
    'tests/unit/brain/test_cli_parsers_grok.py', 'tests/unit/brain/test_specs_grok.py',
]
drafts = []
for rel in draft_paths:
    p = WT / rel
    drafts.append({**pin(p), 'relative_path': rel,
                   'mtime_utc': datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()})
native_dir = WT / '.cache/linux-gate/P6-CHATGPT-CORPUS/run-0001'
native = json.loads((native_dir / 'summary.json').read_text(encoding='utf-8'))
assert native['steps']['pytest-B']['report']['outcomes'] == {'passed': 2327}
assert native['steps']['pytest-B']['report']['failures'] == []
assert native['steps']['pytest-B']['report']['skips'] == {}
assert all(datetime.fromisoformat(native['started_utc']).timestamp() < (WT / p).stat().st_mtime for p in draft_paths)

old_test_nodes = [
    {'path': 'tests/unit/config/test_defaults.py',
     'node': 'test_true_enables_a_provider_or_is_refused_with_its_reason[grok_cli]',
     'remaining': 'ENABLE_OUTCOME[GROK_CLI] still expects arrives in B13 although the draft key check is None.'},
    {'path': 'tests/unit/config/test_loader_fail_closed.py',
     'node': 'test_reserved_adapters_and_pending_providers_cannot_be_enabled_by_a_row',
     'remaining': 'The always-refused provider loop still includes grok_cli.'},
    {'path': 'tests/unit/brain/test_cli_parsers.py',
     'node': 'test_classify_refuses_a_wrong_call',
     'remaining': 'Still expects no-provider-spec ValueError for Grok, now registered by the draft.'},
]
for r in old_test_nodes:
    r['source'] = pin(WT / r['path'])

result = {
    'status': 'READ_ONLY_KIMI_PHASE6_CONTINUATION_POINT_IDENTIFIED_NOT_SOURCE_RELEASE_OR_ACCEPTANCE',
    'same_task': {'provider_phase': 6, 'plan_task': 'B13', 'branch': 'kimi/p6-chatgpt-provider',
                  'worktree': str(WT), 'PR': 13, 'original_owner': 'Kimi Code session kimi-p6 / win-naji',
                  'current_announced_slice': 'B13 Grok continuation after completed Codex corpus',
                  'successor_claim': 'ROOT owns updating the existing claim and preserving draft preimages before edits; no claim/file taken here.'},
    'authorities': [pin(ROOT / p) for p in [
        'docs/HANDOFF.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md',
        '.cache/ROADMAP.md', '.cache/brain-design/PLAN.md',
        '.cache/brain-design/captures/grok/README.md',
        '.cache/brain-design/captures/copilot/README.md',
    ]],
    'relevant_plan_lines': {'brain_B13': '1233-1250', 'provider_prep_contract': '391',
        'Grok_tool_event_lockdown': '432', 'ROADMAP_BR_B13': '315',
        'canonical_latest_Kimi_checkpoint': 'HANDOFF Now: P6-CHATGPT-CORPUS2327 then Grok claimed; work-board rows7539-7540 at inspection'},
    'last_real_completion': {
        'Codex_slice_commit_from_HANDOFF': '9fb874d37',
        'corpus': 'S01-S26 plusK01/K02; CAPTURED S01/S02/S10/S11/S24. The CLI accepts the schema-valid S02 answer; B2 semantic grounding remains separate.',
        'actual_native_summary': pin(native_dir / 'summary.json'),
        'actual_native_log': pin(native_dir / 'pytest-B.log'),
        'started_utc': native['started_utc'], 'python': native['python'], 'machine': native['machine'],
        'snapshot_files': 1219, 'passed': 2327, 'failures': 0, 'skips': 0,
        'kind': 'Focused Linux legB, not full authoritative tools+A+B gate; head field is unknown in native summary.',
        'preservation': 'Do not rerun this unchanged completed Codex cohort. Current Grok draft postdates it, so no donation of2327 acceptance to Grok.',
    },
    'unfinished_existing_draft': drafts,
    'exact_stop_boundary': {
        'cross_memory_method': 'Only last public assistant text parts and terminal event metadata from existing Kimi agent log, never user/tool bodies or credential files. No transcript text is copied into this receipt.',
        'existing_log_actual_path': 'C:/Users/NSDAA/.kimi-code/sessions/wd_crypto_32d84ef57596/session_1ffc745b-ee26-4b26-8550-75911786047c/agents/main/wire.jsonl',
        'shared_memory_path_precision': 'The shared reference note names an older direct wire.jsonl path; the actual current same-session layout is nested under session_/agents/main.',
        'public_text_summary_only': 'Kimi corrected the Grok source constant, removed the Grok never-true key check, updated test_specs and was inspecting enable-map tests.',
        'last_terminal_metadata': 'failed turn/prompt near16:40Z; source file mtimes remain15:19-15:23Z. Error body not inspected; no provider/auth call made.',
        'root_process_evidence': 'ROOT independently reported no project-scoped Kimi CLI worker; GUI process presence is not source-work activity. Explicit user continuation authorizes successor on the same claim, rather than waiting for arbitrary6h.',
    },
    'smallest_unfinished_step': {
        'description': 'Finish the exact enable-map/no-spec original test assumptions where Kimi stopped, preserving every other unavailable-provider and wrong-call control. Claim these three paths before editing.',
        'static_mismatches_not_executed_failures': old_test_nodes,
    },
    'remaining_Grok': [
        'Finalize/review existing six source/test drafts, including provenance-label precision reviewed separately by kr4.',
        'Add the absent providers/grok package and pure prep module (GROK_MEMORY=0 pre-call contract; no process or credential content reads), own focused tests and exact B13 EARLY_BRAIN_PACKAGES row.',
        'Add the absent Grok S01-S26+controls corpus, using retained redacted O2 captures with honest independent expected outcomes/provenance; register it in cli_fixtures and fixture conformance/README.',
        'Implement and actually verify required env/lockdown mutation controls; quota-string proof stays unclaimed without an actual captured quota string.',
        'Run changed focused checks and eventual authoritative coherent-source full gate once root allocates resources; no phase acceptance before those actual results.',
    ],
    'confirmed_absences': {
        'grok_prep': not (WT / 'src/trader_harness/providers/grok/prep.py').exists(),
        'grok_package': not (WT / 'src/trader_harness/providers/grok').exists(),
        'grok_fixture_corpus': not (WT / 'tests/fixtures/brain/grok_cli').exists(),
        'scope_row': 'EARLY_BRAIN_PACKAGES currently contains chatgpt only.',
        'fixture_provider_tuple': 'cli_fixtures.PROVIDERS currently contains Claude/agy/Codex only.',
    },
    'proposed_disjoint_slices_not_claimed': {
        'A_existing_draft': draft_paths + [r['path'] for r in old_test_nodes],
        'B_pure_prep': ['src/trader_harness/providers/grok/__init__.py', 'src/trader_harness/providers/grok/prep.py',
                        'new focused Grok prep test', 'tests/architecture/rules/scope_brain.py'],
        'C_corpus': ['tests/fixtures/brain/grok_cli/*.json', 'tests/unit/brain/cli_fixtures.py',
                     'tests/unit/brain/test_fixture_conformance.py', 'tests/fixtures/brain/README.md',
                     '.cache/brain-impl/p6-grok-corpus/'],
        'coordination': 'Freeze the existing public spec/parser API before corpus outcomes are bound; no two owners edit shared brain_specs/brain_cli/config keys. These are continuation slices of PR13, not new task lanes or memory.',
    },
    'separate_open_debt': [
        'Codex full authoritative gate queued behind Phase4 resources; current focused2327 is not it.',
        'Codex real quota-string capture and required quota mutation unproved; unknown strings remain CLI_ERROR rather than guessed quota.',
        'Grok JSON envelope has no captured tool-event surface; argv-derived lockdown and actual-event proof must remain distinguished. No fabricated captured event or kill credit.',
        'Grok login UI/quota/failure forms remain partly uncaptured; safe local prep/corpus work does not require a new login or account call.',
        'Copilot capture folder is README-only; no prior captured model-call corpus is available to reuse.',
        'B6 supervisor/pre-call runtime contracts and exact later grants remain their owner task; do not add unrelated B6 grants or imply actual READY/portal/runtime/LIVE from B13 parser delivery.',
    ],
    'actions': {'project_imports': 0, 'checks_or_tests_repeated': 0, 'tests_executed': 0,
                'source_or_doc_edits': 0, 'Git': 0, 'process_stop': 0, 'provider_calls': 0,
                'credential_or_auth_file_reads': 0, 'new_memory_or_worktree': 0},
    'Phase4_native_jobs': 'ROOT retains ownership and ongoing jobs are untouched.',
    'phase6_acceptance': False,
}
path = OUT / 'inspection.json'
path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'receipt': pin(path), 'drafts': len(drafts), 'exact_next_original_test_paths': [r['path'] for r in old_test_nodes]}, indent=2))
