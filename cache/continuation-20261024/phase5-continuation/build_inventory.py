from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = Path(__file__).resolve().parent
WT = ROOT / '.claude/worktrees/codex-p5-e0-guardrails'
P4 = ROOT / '.claude/worktrees/codex-phase4-integration'
MEM = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')


def pin(path: Path) -> dict:
    raw = path.read_bytes()
    return {'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}


def top_shapes(value: object) -> object:
    if isinstance(value, dict):
        return {key: {'type': type(item).__name__, 'length': len(item) if isinstance(item, (dict, list)) else None}
                for key, item in value.items()}
    return {'type': type(value).__name__, 'length': len(value) if isinstance(value, list) else None}


def main() -> None:
    verify = ROOT / '.cache/p5-design/verify'
    tables = ROOT / '.cache/p5-design/tables'
    reports = {name: json.loads((ROOT / f'.cache/claude-85437152/laneB/{name}.json').read_text(encoding='utf-8'))
               for name in ('P5-P1', 'P5-P2')}
    source_paths = ('tests/architecture/rules/exec_static.py', 'tests/architecture/test_exec_static.py')
    drafts = {path: pin(WT / path) for path in source_paths}
    api = {
        'TradeIntent': 'risk_intent.py', 'RiskVerdict': 'risk_verdict.py',
        'ApprovedOrderIntent': 'risk_verdict.py', 'RiskCode': 'risk_codes.py',
        'AccountState': 'risk_inputs.py', 'RiskInputs': 'risk_inputs.py',
    }
    type_map = []
    for name, filename in api.items():
        path = P4 / 'src/trader_domain' / filename
        tree = ast.parse(path.read_text(encoding='utf-8'))
        node = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == name)
        type_map.append({'type': name, 'line': node.lineno, **pin(path)})
    data_shapes = {name: top_shapes(json.loads((tables / name).read_text(encoding='utf-8')))
                   for name in ('wire_facts.json', 'rc_ft.json', 'ex_t.json', 'sources.json')}
    author_status = {name: {'impl_status': report.get('impl', {}).get('status'),
                            'review_count': len(report.get('reviews', [])),
                            'fix_status': report.get('fix', {}).get('status'),
                            'windows_result': report.get('fix', {}).get('windows_result', report.get('impl', {}).get('windows_result')),
                            'linux_result': report.get('fix', {}).get('linux_result', report.get('impl', {}).get('linux_result')),
                            'source': pin(ROOT / f'.cache/claude-85437152/laneB/{name}.json')}
                     for name, report in reports.items()}
    receipt = {
        'status': 'READ_ONLY_PHASE5_DELTA_INVENTORY_NO_ACCEPTANCE',
        'authority': {
            'current_instruction': 'ROOT reports explicit latest human authorization to finish Phase4, Phase5 and Phase6. Current provider account/subscription state is not a coding prerequisite; no provider calls occur in Phase5 (P5PLAN441).',
            'handoff': pin(ROOT / 'docs/HANDOFF.md'), 'roadmap': pin(ROOT / '.cache/ROADMAP.md'),
            'P5_plan': pin(ROOT / '.cache/p5-design/PLAN.md'), 'P4_plan': pin(ROOT / '.cache/p4-design/PLAN.md'),
            'memory_index': pin(MEM / 'MEMORY.md'),
            'memory_interpretation': 'Existing Claude MEMORY index explicitly names HANDOFF as CURRENT state; old dated memory is historical. No replacement memory is created.',
        },
        'H5_01': {
            'authority': 'P4PLAN1455-1456; P5PLAN63-71; PR9 report153 and canonical report128 say reuse types',
            'status': 'L0_TYPES_EXIST_ON_CURRENT_PHASE4_REVIEW_SOURCE_REUSE_DO_NOT_REBUILD',
            'types': type_map,
            'event_payloads_source': pin(P4 / 'src/trader_domain/risk_records.py'),
            'event_payloads': ['TradeApproved242', 'TradeRejected259', 'LimitBreached272',
                               'LimitsChanged282', 'KillSwitchEngaged291', 'KillSwitchReleased310',
                               'RiskEvent discriminated union323', 'RiskEventRecord488'],
            'boundary': 'This is interface availability, not formal Phase4/P5 acceptance. H5-02 dispatch recheck, H5-03 durable lifecycle, H5-04 reconciled durable AccountReader and later execution integration remain Phase5 work; do not call MemoryRiskRepository durable.',
        },
        'P1': {
            'status': 'COMPLETED_SAVED_RESEARCH_REUSE', 'source_rows': 'ROADMAP218; P5PLAN1973-1982; HANDOFF1820-1824/2054-2061',
            'author': author_status['P5-P1'], 'canonical_files': [pin(path) for path in sorted(verify.glob('*.md'))],
            'final_INDEX_fact_counts': {'facts': 25, 'VERIFIED': 4, 'CONTRADICTED': 1, 'STILL_UNVERIFIED': 20},
            'preserved_delta': pin(verify / 'KIMI-RECHECK-2026-10-23.md'),
            'note': 'FinalINDEX/fix supersede original report5/1/19; no new external reading or native test required for this completed scratch task. Stale location warning in INDEX is historical: actual27files and raw are in canonical shared cache.',
        },
        'P2': {
            'status': 'COMPLETED_SAVED_DATA_TABLES_REUSE_AT_E6', 'source_rows': 'ROADMAP219; P5PLAN1983; HANDOFF1820-1824',
            'author': author_status['P5-P2'], 'canonical_files': [pin(path) for path in sorted(tables.iterdir()) if path.is_file()],
            'recorded_counts': {'wire_rows': 189, 'RC_rows': 31, 'EX_rows': 18, 'assertions': 223, 'switches': 21, 'citations': 1086},
            'json_top_shapes': data_shapes,
            'saved_controls': 'Builder/checker0errors, checker0warnings, six injected defects detected, two BOTH reversals detected, relocation/idempotence checks recorded in finalfix and README. No repeat run performed.',
            'remaining_adoption': ['E6 copies vetted facts into contract fixtures; no FakeBinance production/test implementation exists from this scratch delivery alone.',
                                  'Before adoption reconcile finalP1 recommendations with proposed P2 switches/defaults and current later amendments; preserve explicit unknowns rather than assume verified exchange behavior.',
                                  'P2 finalfix open items: EX-T03 volatilejournal/D14; RC-FT30 immediate query-lag variant; HTTP200 statusREJECTED classification;21unverified dapi halves; RC-FT29 core-hung/S8/RC-U09. These are scoped future owners, not reason to redoP1/P2.'],
        },
        'active_claims': [
            {'task': 'P5 E0 independent guardrail preparation', 'owner': 'Codex01a16a93 ROOT/win-naji',
             'branch': 'codex/p5-e0-guardrails', 'worktree': str(WT),
             'status_in_board': 'DEFERRED historical Phase4 priority; two-file WIP retained; latest direct user request now resumesPhase5 but ROOT must update this claim before any edits',
             'source': 'HANDOFF workboard +Now753-766', 'draft_pins': drafts},
            {'task': 'Verify28STILL_UNVERIFIED general facts', 'owner': 'Kimi former claim; paused/unclaimed after Phase6 transition',
             'source': 'HANDOFF verification board row; separate from completedP5-P1/P2',
             'status': 'Do not treat as an active P5 code owner or rerun finished seven P1 readings'},
        ],
        'smallest_independent_next_task': {
            'id': 'P5-E0-static-component-continuation',
            'files': list(source_paths), 'reuse': 'Existing draft53Windows-focused passes recorded in HANDOFF; raw receipt path not established in this inventory. No new execution credited.',
            'do': ['After ROOT claim/sync, resume the same existing draft, retain all breaking fixtures and exact boundaries.',
                   'Finish scoped Ruff/format/strict-mypy cleanup; if AST-equivalent, preserve prior behavior proof and do not replay routine53Windows checks without dependency cause.',
                   'Rebind helper dependencies to the coherent current source by ordinary reviewed integration, then one meaningful native focused scanner acceptance; no product/order code or grants.',
                   'Only after this component, claim the shared fullE0 tables/contracts/security work separately.'],
            'independence': 'Two test/scanner files only; no live writes, credentials, accounts, provider calls, source97e mutation or edits to active P4 shared files.',
            'not_full_E0': True,
        },
        'full_E0_remaining': {
            'authority': 'P5PLAN1007-1038',
            'paths': ['tests/architecture/rules/scope.py', 'tests/architecture/test_tripwires.py', 'pyproject.toml',
                      'tests/architecture/rules/contracts.py', 'tests/architecture/test_import_contracts.py',
                      'tests/security/test_write_path_confinement.py', 'tests/security/test_no_withdraw_path.py'],
            'obligations': 'Empty PHASE5 grant/package pins; five import contracts +breaking fixtures; endpoint/write-path security pins; all five E0 mutations; authoritativeP5-E0GREEN.',
            'amendment_precedence': 'E0 line1022 live_authorized blanket persistence ban is superseded by P5AMENDMENT3 at2023-2029 and SI amendment5; preserve valid durable LiveAuthorization. Existing draft documents this correctly.',
            'acceptance_dependencies': 'P5PLAN402-413 and ROADMAP332 retain formal P4-V/LX-V/B12 accepted-source prerequisites. Latest human allows parallel claimed preparation; do not invent completed gates or a subscription barrier.',
        },
        'remaining_phase5': 'E1-E19/H1-H5/P5-V implementation and genuine acceptance remain open; existing execution/recon/sim packages are stubs. P1/P2 data and H5-01 types do not establish OMS, durable recovery or write authority.',
        'no_code_git_tests_native_provider_or_credential_operations': True,
    }
    dest = OUT / 'inventory.json'
    dest.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'receipt': str(dest), 'sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
                      'verify_files': len(receipt['P1']['canonical_files']), 'table_files': len(receipt['P2']['canonical_files']),
                      'draft_pins': drafts, 'table_shapes': data_shapes}, indent=2))


if __name__ == '__main__':
    main()
