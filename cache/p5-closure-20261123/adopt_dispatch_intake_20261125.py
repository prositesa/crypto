from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = '92fe26c4712fddadec53fa39c6fccc98709b3ce5'
BEFORE = '4321037c67d7ef07344652847314459cf4fce225'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('dispatch_intake_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('dispatch_intake_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
core = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/dispatch-text-job-20261125'
fixture = R / '.cache/p5-native-initial-intake-20261125/frozen-v2'
specs = (
    ('src/trader/store/repos/paper_risk.py', core / 'paper_risk.candidate.py', '40439b77e14b0132149905ebd0e638499c35e600f4bbd1a1b450200590da0c0c'),
    ('src/trader/store/repos/paper_protection.py', core / 'paper_protection.candidate.py', '59dcf8b07e41ab6acbd4e196f325c2bca4997ce1609e9ebfa01feaecbf9240b5'),
    ('tests/unit/service/test_native_paper_market_refresh.py', fixture / 'candidate.py', 'f3ea05fd7605817abfe2fee2db1295b0cf0db0fc91fd390df36adaf7ffd1c999'),
)
originals, candidates = {}, {}
for target, path, digest in specs:
    originals[target] = (R / target).read_bytes()
    assert originals[target] == g.runner(['git', '-C', str(R), 'show', BASE + ':' + target]).stdout
    candidates[target] = path.read_bytes()
    assert sha(candidates[target]) == digest

class RestoreDispatch(ast.NodeTransformer):
    calls = 0
    helper = 0

    def visit_ImportFrom(self, node):
        if node.module == 'copy':
            assert [n.name for n in node.names] == ['deepcopy']
            return None
        node.names = [n for n in node.names if n.name != '_dispatch_record_from_json']
        return node if node.names else None

    def visit_FunctionDef(self, node):
        if node.name == '_dispatch_record_from_json':
            expected = ast.parse('def _dispatch_record_from_json(data: bytes) -> DispatchRecord:\n    "Decode supplied dispatch DATA; no currentness or physical authority."\n    def parse() -> DispatchRecord:\n        return DispatchRecord.from_body(loads_strict(data))\n    return once_by_bytes_detached("paper_risk.DispatchRecord.from_json", data, parse, deepcopy)\n').body[0]
            assert ast.dump(node) == ast.dump(expected)
            self.helper += 1
            return None
        return self.generic_visit(node)

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == '_dispatch_record_from_json':
            assert len(node.args) == 1 and not node.keywords
            self.calls += 1
            return ast.Call(func=ast.Attribute(value=ast.Name(id='DispatchRecord', ctx=ast.Load()), attr='from_body', ctx=ast.Load()), args=[ast.Call(func=ast.Name(id='loads_strict', ctx=ast.Load()), args=node.args, keywords=[])], keywords=[])
        return node

restore = RestoreDispatch()
for target, _, _ in specs[:2]:
    assert ast.dump(restore.visit(ast.parse(candidates[target]))) == ast.dump(ast.parse(originals[target]))
assert restore.calls == 7 and restore.helper == 1

class RestoreFixture(ast.NodeTransformer):
    helpers = 0
    contexts = 0

    def visit_Import(self, node):
        node.names = [n for n in node.names if n.name != 'json']
        return node if node.names else None

    def visit_ImportFrom(self, node):
        added = {'trader.risk.engine': {'PreviewPacket'}, 'trader.risk.memory_store': {'AdmissionStamp'}, 'trader_domain.risk_inputs': {'GlobalQuality', 'SymbolQuality'}, 'trader_domain.risk_intent': {'TradeIntent'}}
        node.names = [n for n in node.names if n.name not in added.get(node.module, set())]
        return node if node.names else None

    def visit_FunctionDef(self, node):
        if node.name in {'_initial_quality_facts', '_initial_packet_facts', '_initial_intake_returned_facts'}:
            self.helpers += 1
            return None
        return self.generic_visit(node)

    def visit_With(self, node):
        self.generic_visit(node)
        if len(node.items) == 1 and isinstance(node.items[0].context_expr, ast.Call) and isinstance(node.items[0].context_expr.func, ast.Name) and node.items[0].context_expr.func.id == '_initial_intake_returned_facts':
            assert ast.dump(node.items[0].context_expr) == ast.dump(ast.parse('_initial_intake_returned_facts(actual, monkeypatch)', mode='eval').body)
            assert len(node.body) == 3 and isinstance(node.body[-1], ast.Assert)
            assert ast.dump(node.body[-1].msg) == ast.dump(ast.parse('intake_facts()', mode='eval').body)
            node.body[-1].msg = None
            self.contexts += 1
            return node.body
        return node

restore_fixture = RestoreFixture()
test_path = specs[2][0]
assert ast.dump(restore_fixture.visit(ast.parse(candidates[test_path]))) == ast.dump(ast.parse(originals[test_path]))
assert restore_fixture.helpers == 3 and restore_fixture.contexts == 1
patches = ((core / 'dispatch-json.patch', '4d2b6f4690c9cfad567e95626ea9de6d7914bd9dc6ff2c1ee782a27edfa80e1d'), (fixture / 'proposal.patch', '06e7779942932a5ef471a7e57e7aae4d4e4b5e5c5995701842ed8b55682907f4'))
for patch, digest in patches:
    assert sha(patch.read_bytes()) == digest
    g.runner(['git', '-C', str(R), 'apply', '--check', str(patch)])
out = A / 'dispatch-intake-data-20261125'
out.mkdir(exist_ok=False)
custody = R / '.cache/p5-closure-20261123/preserve_source_packet.py'
for owner, manifest, digest in (('core', core / 'final-delivery.json', 'c323c44e2caa148034229464cfbe11413e81671f8791b3c4e9c6f65396e92a7b'), ('fixture', fixture / 'packet.json', '8fcfff27fc1c2626710d8c025a98c7473f9f17da8923738d2fdcd0cdb36c9cc3')):
    dest = out / 'supporting-packet' / owner
    dest.mkdir(parents=True)
    result = g.runner(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(custody), str(manifest), digest, str(dest)])
    (out / (owner + '-custody.json')).write_bytes(result.stdout)
rows = [dict(path=target, base_sha256=sha(originals[target]), sha256=sha(candidates[target])) for target, _, _ in specs]
proof = dict(base=BASE, before=BEFORE, paths=rows, source_ACK='P5-DISPATCH-DATA-AND-INITIAL-FACTS-20261125', root_claim='Root01a20925/NAJI', phase_acceptance=False, independent_review='PENDING_COMBINED_ACTUAL_SOURCE', code_full_ast_inverse=True, original_argument_ast_held=True, fixture_original_operations_assert_predicates_held=True, no_clock_query_retry_or_deadline_change=True)
(out / 'source-ack-before-write.json').write_text(json.dumps(proof, indent=2) + '\n')
for target, _, _ in specs:
    (R / target).write_bytes(candidates[target])
for patch, _ in patches:
    g.runner(['git', '-C', str(R), 'apply', '--reverse', '--check', str(patch)])
msg = ('Source ACK P5-DISPATCH-DATA-AND-INITIAL-FACTS-20261125: exact Core40439b77/59dcf8b0 dispatch DATA decoder plus SourceReuse f3ea05fd finite initial-intake facts adopted together over92fe. Seven exact original bytes arguments route through one private strict parser and existing detached helper/deepcopy; public DispatchRecord/from_body/Self unchanged. Root complete old AST inverse verified on both Store files, including setting93cc unchanged. Fixture original calls/assert predicates/clock/read/retry/budgets unchanged after stripping only diagnostic helpers/context/lazy failure message. No fixture repair guessed: live peer/production observation were already present; bounded original returned packets only, no proven final-judge association or new read, refs cleared finally. Source packets c323c44e/8fcfff27 fully hash-preserved under observed schema. One actual combined full frozen static and SAME integrated source review next, then changed original NEW4/Fill x86/test3 diagnostics. Prior92 NEW4boundedGREEN4/aff1e944, x86 physicalreadRED/f976560d, native STALE before protection/bb7fd7ae all retained. No current runtime or savings. Root auto sync38436 continues lock-only retries separately. All18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Exact layers through92fe plus current two-Store dispatch DATA/one-test initial facts union. Complete original Store AST/bytes arguments and fixture operations/predicates held; current source gates pending.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Combined dispatch DATA/initial-intake diagnostic source adopted; one full frozen static and SAME actual source review then changed diagnostics pending. All final acceptance/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Combined dispatch DATA/initial-intake facts source adopted. Actual combined static/review and changed diagnostics next; prior x86 deadline/native early STALE held, all18OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Seven private dispatch DATA reuse sites plus finite early-intake facts; all real5s6s/I/O/parent/current/FULL checks held. No current runtime pass or causal savings. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Core seven-site40439b77/59dcf8b0 adopted; public API and complete old AST normalization held. Author lease returned, Root combined gates/runs. |\n',
    '| P5-NATIVE-INTAKE-CACHE-20261125 |': '| P5-NATIVE-INTAKE-CACHE-20261125 | Root Codex01a20925 / NAJI | SourceReuse finite returned-facts f3ea05fd adopted, original calls/predicates held; no guessed fixture fix/clock/read/retry. Root combined review/actual native measurement pending, author lease returned. |\n',
}
p = R / 'docs/HANDOFF.md'
lines = p.read_text().splitlines(keepends=True)
for prefix, replacement in replacements.items():
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = replacement
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
lines = p.read_text().splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Reuse dispatch DATA and measure the actual early refusal\n\nOne real risk-event validation and protection observation decode the identical dispatch bytes repeatedly. Use one private bytes parser with fresh deepcopy returns inside the existing job; preserve each original encode/canonical-text argument and public DispatchRecord semantics. Keep every outer real check and complete inverse proof. A native run that stops at STALE initial intake never tested protection: capture bounded original returned facts without new clock/read/retry or guessed peer changes; lazy assertion diagnostics preserve old predicates and report missing/final-judge association as UNKNOWN. Packet custody reads actual absolute/relative-row or relative-artifact manifests and validates all hashes before copying.\n', newline='\n')
files = [target for target, _, _ in specs] + ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'fix: reuse dispatch data and observe original intake facts', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof.update(head=head, clean=not bool(g.git(R, 'status', '--porcelain')))
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_current_root_code_head=head, p5_dispatch_intake_union=proof, p5_live_runtime_jobs=0, updated_utc=datetime.now(timezone.utc).isoformat(), next='One actual combined full frozen static and SAME source review, then changed original NEW4/Fill x86/native test3 diagnostics; all18OPEN.')
p.write_text(json.dumps(value, indent=2) + '\n')
for name in ('adopt_dispatch_intake_20261125.py', 'preserve_source_packet.py'):
    (C / '.cache/p5-closure-20261123' / name).write_bytes(Path(__file__).with_name(name).read_bytes())
print(json.dumps(dict(head=head, base=BASE, paths=3, phase_acceptance=False)))
