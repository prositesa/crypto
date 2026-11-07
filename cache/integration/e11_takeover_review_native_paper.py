import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1'
HEAD = '59171373732830135a189a212053c5ef5476804a'
SOURCE = 'f1f9509f6e0fdf1efe7515d39cb92e785dbe2f56'
PHYSICAL = '611d334275eaeeee7e8d7d7e63ad7e33e8564a5e'
OLD = '83c584362103b039bf35335179c21974da0147ab'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def nodes(raw: bytes) -> dict[str, ast.AST]:
    result = {}
    for node in ast.parse(raw.decode('utf-8')).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            result[node.name] = node
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        result[node.name + '.' + child.name] = child
    return result

assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain').strip()
assert git('diff', '--name-only', SOURCE, HEAD).decode().splitlines() == ['docs/HANDOFF.md']
assert git('merge-base', PHYSICAL, SOURCE).decode().strip() == PHYSICAL
out = Q / 'INDEPENDENT_NATIVE_OWNER_EXPIRY_REVIEW_E11_TAKEOVER_OPEN1.json'
assert not out.exists()
expiry = json.loads((Q / 'native-expiry-v1/SOURCE_PROOF.json').read_text(encoding='utf-8'))
pins = {}
for path, expected in expiry['files'].items():
    raw = git('show', SOURCE + ':' + path)
    assert sha(raw) == expected and raw == (W / path).read_bytes()
    pins[path] = expected
for path in ('src/trader/risk/inputs.py', 'src/trader/risk/memory_store.py', 'src/trader/store/repos/paper_risk.py'):
    raw = git('show', OLD + ':' + path)
    assert raw == (W / path).read_bytes()
    pins[path] = sha(raw)
plan = R / '.cache/p5-design/PLAN.md'
assert sha(plan.read_bytes()) == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
assert 'P5 AMENDMENT 5' in plan.read_text(encoding='utf-8')
np = 'src/trader/risk/native_paper.py'
engine = 'src/trader/risk/engine.py'
old_nodes, current_nodes = nodes(git('show', OLD + ':' + np)), nodes((W / np).read_bytes())
inverse = json.loads((Q / 'native-owner-v2/CURRENT_SOURCE_INVERSE_PROOF.json').read_text(encoding='utf-8'))
pure_exact, pure_body_exact, pure_typed_delta = [], [], []
for name in inverse['pure_native_paper_nodes_exact']:
    before, after = old_nodes[name], current_nodes[name]
    if ast.dump(before) == ast.dump(after):
        pure_exact.append(name)
    else:
        pure_typed_delta.append(name)
    before_body, after_body = getattr(before, 'body', None), getattr(after, 'body', None)
    if before_body is not None and ast.dump(ast.Module(body=before_body, type_ignores=[])) == ast.dump(ast.Module(body=after_body, type_ignores=[])):
        pure_body_exact.append(name)
assert ast.dump(nodes(git('show', OLD + ':' + engine))['RiskEngine._expire']) == ast.dump(nodes((W / engine).read_bytes())['RiskEngine._expire'])
record = {
    'reviewer': 'e11_takeover / Root01a187fc / win-naji, nonauthor readonly integrated review',
    'utc': datetime.now(timezone.utc).isoformat(),
    'source_head': HEAD,
    'product_source': SOURCE,
    'physical_issued_work_fix': PHYSICAL,
    'previous_review_source': OLD,
    'sha256': pins,
    'disposition': 'SOURCE_OPEN1_BACKEND_ORIGIN; ORIGINAL_NP_PHYSICAL_01_AND_NP_ISSUED_WORK_02_SOURCE_CLOSED; NATIVE_UNRUN',
    'scope': {
        'plan': str(plan),
        'plan_sha256': sha(plan.read_bytes()),
        'effective': 'Original P5 PAPER/E4/E15/S9 obligations and P5 AM5 boundaries; actual paper.db/FULL owner required. No Core exchange write, LIVE, S9/config/fee/prepared/default composition or phase acceptance introduced.',
        'rule_inputs': {p: sha((R / p).read_bytes()) for p in ('AGENTS.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md')},
    },
    'closed_original_findings': [
        {
            'id': 'NP-PHYSICAL-01',
            'source_disposition': 'CLOSED_SOURCE, native verification remains UNRUN',
            'trace': 'PaperRepository._publish_native_decision actual original Writer callback revalidates current fingerprint/owner/financial/Clock/publication/cut in same FULL; original PaperRiskRepository _home/require_full, independent risk audit rows, economic predecessor and outbox CAS remain. Only after WriterConnection.transaction returns from actual COMMIT, original Store issues and registers NativePaperPhysicalCommit and calls owner._account_physical before fallible replay/observer checks. Actual registry verification authenticates finance; latest financial predecessor identities must match, then after financial fields+digest publish under short no-I/O lock while retaining latest.clock/latest.market. Observer cancellation/closed state/deadline do not prevent accounting; later observer permission separately refuses.',
            'tests_read': 'Whole real-FULL cancel/expire schedules use original transaction wrapper, independent native reader proving committed rows while Writer return is held, actual original clock invalidation, physical reaping and digest/revision comparison with actual restored Store. Both remain UNRUN; they are meaningful controls, not measured acceptance.',
        },
        {
            'id': 'NP-ISSUED-WORK-02',
            'source_disposition': 'CLOSED_SOURCE for actual original backend, native verification remains UNRUN',
            'trace': 'Work retains seal plus exact owner._works dictionary->frozen _WorkCapture registration, original root/Task/backend/config/publisher/Clock/controller/expected identity+strict coordinates/canonical unit bytes/kind/expiry/once-armed horizon. Every consumed work check reauthenticates this capture. Original PaperRepository holds separate actual post-FULL and actual Writer-return registries keyed by that exact Work; fabricated result pointers or hash-consistent receipts cannot replace them. Failed unknown work remains held; physical worker reaping precedes accounted retirement, borrowed Writer is not disposed.',
            'tests_read': 'Whole unissued exact sealed Work refusal; genuine pending work unit/expected/registry tampering; hostile ForeignPublisher physical/no-change/read fabrication against original real backend; late cancellation before actual write retains debt. All new/current native cases UNRUN.',
        },
    ],
    'findings': [
        {
            'id': 'NP-BACKEND-ORIGIN-03',
            'severity': 'P1',
            'state': 'OPEN, acknowledged independently by UID via Root; no source refutation',
            'location': 'src/trader/risk/native_paper.py:NativePaperBackend.__init__/check_metadata/verify_physical/_issue_native_paper_backend and NativePaperRiskRepository.__init__',
            'cause_from_exact_source': 'Backend constructor accepts same-object MethodType callbacks and seal, derives source/writer/financial/settings/schema through getattr, and captures the caller-supplied __func__ values themselves as _operations. check_metadata compares only back to those captured functions; verify_physical calls the caller-donated _committed verifier. NativePaperRiskRepository accepts this exact backend type, invokes its restore/_bind and issues real registered work without proving actual PaperRepository issued that backend. A ForeignBackend shell can therefore donate _committed/_returned verifiers and counterfeit native restore/accounting. Actual PaperRepository.native_binding checks fixed original functions only when that separate entrypoint happens to be used.',
            'why_existing_tests_do_not_cover': 'ForeignPublisher fabrication controls intentionally retain a genuine original backend and its real Store registries. They do not construct an unissued backend whose registry verifiers themselves are donated.',
            'required_next': 'Author first measures an exact backend-shell/unissued-backend causal control against current original source once F exclusivity is released; preserve its result before remedy under no-guessing law. Then enforce actual original backend issuance and exact physical/return verifier provenance through the owner construction and every consumed path, with original real-backend positive control. Do not replace this with module/name/shape/ready flags or weaken Store custody. Rerun only changed/affected controls and qualify all owners through clean pregate/printed affected leg before any train acceptance.',
            'execution': 'No counterfeit object/test was executed by reviewer; source finding and owner acknowledgement only.',
        },
    ],
    'expiry_review': {
        'source_trace': 'RiskEngine native-only async branches call expire_due_async; original _expire/Memory/LIVE behavior remains. Actual owner captures one original RepositoryClock corrected reading with no caller timestamp. Missing usable time returns None without submitting work. Root identity must remain current; _ExpiryCut is tied to actual owner/Task/root/controller/Clock/config and separately registered immutable tuple. Work/frozen capture authenticates original cut, kind and once-only observation deadline. Actual backend recalculates original expire +_lifecycle_unit, publishes original LIFECYCLE STEP and independent physical receipt in same FULL, accounts finance separately, then observer validates actual Writer return and current original custody before once retirement. No host-time substitute, refresh, extra approval or policy appears.',
        'original_algorithms': 'trader_domain.risk_reservations.expire and MemoryRiskRepository lifecycle helpers are reused; financial/audit/head/receipts/source siblings preserve original lifecycle semantics. Real dispatched/unknown holds remain held; pure DATA expiry tests compare original expire, replay and repeated no-op.',
        'test_boundary': 'New pure3 +service2 expiry controls are UNRUN. Service controls cover no usable clock/no effect and rejected donated future cut. Actual positive corrected-clock expiry through the real Store is still unqualified until original clock producer integration; pure future-time calculation is DATA, never native issuance.',
        'backend_dependency': 'New expiry uses same still-OPEN backend origin path; no independent readiness granted.',
    },
    'qualification': {
        'pure_full_ast_exact_count': len(pure_exact),
        'pure_body_exact_count': len(pure_body_exact),
        'pure_typed_delta': pure_typed_delta,
        'old_engine_expire_ast_exact': True,
        'unchanged_inputs_memory_paper_risk_full_bytes': True,
        'original_source_proof': 'native-owner-v2/CURRENT_SOURCE_INVERSE_PROOF.json (611d334); native-expiry-v1/SOURCE_PROOF.json (f1f9509). Existing static and H5 anchor inventories reused as source-only evidence; not execution.',
        'native_cases': 'Combined65 UNRUN per current owner packet; no Docker/native, test import, product source edit, gate or merge performed.',
    },
    'full_remaining': 'Backend-origin causal/remedy/native; full current all-owner pregate/affected/native x86+ARM+whole gate/integrated train/verified merge; actual native corrected clock, S9 restoration with genuine economic predecessor and time/flow, original native settings/fee activation, prepared-entry/lifecycle/default factory and deployment/full phases5/6 acceptance remain OPEN. Existing source-only deliveries do not mint readiness or authority.',
    'e11_task_hold': 'Same QUERY head446177, productc0fa/testaf52 unchanged; current pregate RED8335 preserved, causal native1UNRUN during exclusiveTRAIN6F, no unnecessary bed dependency merge or metadata4 replay.',
}
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain').strip()
out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('REVIEW', str(out))
print('SHA256', sha(out.read_bytes()))
print(json.dumps(record['qualification'], ensure_ascii=False, indent=2))
