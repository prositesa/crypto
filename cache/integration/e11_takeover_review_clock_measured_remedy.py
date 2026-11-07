import ast
import copy
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-clock'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1'
HEAD = 'e5bbe0e331275c3bce71e887421b14d0a0965836'
OLD = '8909860ca8c2401ad9b1a799443388cb844b26a1'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

observed_head = git('rev-parse', 'HEAD').decode().strip()
assert git('diff', '--name-only', HEAD, observed_head).decode().splitlines() in ([], ['docs/HANDOFF.md'])
assert not git('status', '--porcelain').strip()
out = Q / 'measured-remedy-v1/INDEPENDENT_MEASURED_CLOCK_REMEDY_REVIEW_E11_OPEN2.json'
assert not out.exists()
proof = json.loads((Q / 'measured-remedy-v1/SOURCE_PROOF.json').read_text(encoding='utf-8'))
for path, expected in proof['files'].items():
    assert sha((W / path).read_bytes()) == expected
    assert (W / path).read_bytes() == git('show', HEAD + ':' + path)
old_tests = ast.parse(git('show', OLD + ':tests/unit/service/test_paper_clock.py').decode('utf-8'))
new_tests = ast.parse((W / 'tests/unit/service/test_paper_clock.py').read_text(encoding='utf-8'))
old = {n.name: n for n in old_tests.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
new = {n.name: n for n in new_tests.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}
assert len(old) == 8
fixture = 'test_replacing_observed_runtime_result_with_another_real_repository_is_refused'
assert all(ast.dump(node) == ast.dump(new[name]) for name, node in old.items() if name != fixture)

class InverseSettings(ast.NodeTransformer):
    def visit_Assign(self, node: ast.Assign) -> ast.AST | None:
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'settings':
            assert ast.dump(node.value) == ast.dump(ast.parse('settings_at(tmp_path)', mode='eval').body)
            return None
        return self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> ast.AST:
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == 'NativePaperRuntime' and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == 'settings':
            node.args[0] = ast.parse('settings_at(tmp_path)', mode='eval').body
        return node

assert ast.dump(InverseSettings().visit(copy.deepcopy(new[fixture]))) == ast.dump(old[fixture])
callees = ('src/trader/admin/ctl/clock_service.py', 'src/trader/adapters/binance/client.py', 'src/trader/risk/memory_store.py', 'src/trader/sys/service/paper_runtime.py')
callee_pins = {}
for path in callees:
    raw = (W / path).read_bytes()
    assert raw == git('show', OLD + ':' + path)
    callee_pins[path] = sha(raw)
cause = Q / 'causal-measurements-v2/CAUSES.json'
assert sha(cause.read_bytes()) == proof['measured_before_causes']['sha256']
record = {
    'reviewer': 'e11_takeover nonauthor; SAME integrated clock review batch',
    'utc': datetime.now(timezone.utc).isoformat(),
    'source': HEAD,
    'observed_docs_only_head': observed_head,
    'predecessor': OLD,
    'source_sha256': proof['files'],
    'original_callee_sha256': callee_pins,
    'disposition': 'ORIGINAL_THREE_MEASURED_FINDINGS_SOURCE_CLOSED; NEW_TWO_BOUNDARIES_OPEN_MEASUREMENT; NATIVE13_UNRUN',
    'reused_reviews': 'Original UID review96d06 and supplementa881 retained; source sound regions reused, no duplicate native/static pass.',
    'reused_actual_cause': {'path': str(cause), 'sha256': sha(cause.read_bytes()), 'scope': 'Isolated stdlib process-loop interrupt causality, exact pure original predicate/helper AST and real stdlib mkdir refusal; no actual Store/native clock acceptance.'},
    'closed_original': [
        {'id': 'PAPER-CLOCK-FIXTURE-01', 'source_result': 'CLOSED', 'trace': 'One genuine Settings now constructed once and shared by both actual independent runtimes. Original8 test bodies: seven full AST exact and this one exact after inverse of only Settings reuse. Original actual helper mkdir semantics and all target ownership assertions retained.'},
        {'id': 'PAPER-CLOCK-INTERRUPT-02', 'source_result': 'CLOSED for measured separate-task interrupt cases', 'trace': 'Actual separately retained run task catches BaseException into private _OperationOutcome after original operation/finally unwinds, then original observing task consumes outcome and rethrows SAME original process-interrupt object after attempted restrictive close and shielded drain. Withdrawal/drain error is retained separately without replacing carried original. _observe retrieves normal outcome instead of letting process interrupt escape a separate Task. Loan/session references survive cancellation or failed close, retirement requires actual original close return; borrowed runtime/Writer/transport are not disposed.'},
        {'id': 'PAPER-CLOCK-ORIGINAL-METHOD-03', 'source_result': 'CLOSED for original dynamically compared runtime/service methods', 'trace': 'Trusted original runtime getters, repository clock, ReadClient binding, base/retained session open, service measurement methods and original reader/controller functions are captured once at module initialization; immutable mapping identities replace fresh mutable class-comparison targets. Constructor/current checks call captured original runtime proof and compare bound self+func identity. New actual class replacement control accompanies original instance replacement. Omitted public invalidate remains separately OPEN below, not hidden under this bounded closure.'},
    ],
    'new_findings': [
        {'id': 'PAPER-CLOCK-COMBINED-ERROR-04', 'severity': 'MEDIUM', 'state': 'OPEN_MEASUREMENT, Root acknowledged and measures before remedy', 'location': '_SessionLoan.send/aclose and original _BinanceClockService.calibrate_adapter finally before NativePaperClockBundle._invoke outcome', 'exact_source_trace': 'If actual original session.send raises SystemExit/KeyboardInterrupt and original session.aclose raises a later RuntimeError in the original calibrate_adapter finally, Python replaces the first exception before outer run catches it. SessionLoan does not retain the first process interrupt; the carrier sees only later close error. Current4 process controls cover send interrupt with successful close OR close interrupt, not this combined fault.', 'required_next': 'Reuse currente5 unchanged while Root measures original finally-priority in bounded isolated host proof. Then retain actual first process interrupt at actual SessionLoan boundary before original finally, keep later close error/session debt separately, rethrow exact original on original observer after truthful attempted cleanup. Preserve original base clock algorithm, no guessed patch/host result promoted to native acceptance.'},
        {'id': 'PAPER-CLOCK-SERVICE-INVALIDATE-05', 'severity': 'MEDIUM', 'state': 'OPEN_MEASUREMENT, Root acknowledged and measures before remedy', 'location': '_ClockService.invalidate ->self._original.invalidate; _SERVICE_METHODS', 'exact_source_trace': 'Public exposed service.invalidate dynamically invokes original-service.invalidate, but captured service map omits invalidate. Replacing _BinanceClockService.invalidate with a no-op after trusted module load is not rejected by either surrounding require_current_metadata call. Captured controller.invalidate used by bundle.close cannot help when replaced service method never calls it. This is an actual consumed path with concrete missing original identity, not an arbitrary Python adversary expansion.', 'required_next': 'Root measures exact original guard/call path before repair. Pin/check/call actual original service invalidate within same bounded supplier scope and add meaningful original native invalidation positive/replacement refusal after native turn release. Preserve original controller/root algorithm and borrowed owner lifetimes.'},
    ],
    'actual_control_review': 'Read full actual current source and meaningful test delta. Four native isolated process-session controls use actual original PAPER Store/runtime/clock/session, SAME exception object, actual original send/close, truthful resource debt and no borrowed owner disposal; bounded subprocess starts its own session and kills whole session at timeout. Existing actual response/session holds use real asyncio tick, retain private operation through observer cancellation and verify restrictive clock snapshot/no financial digest change. Transport bodies explicitly unsigned DATA; no actual private network/peer/Root acceptance. All13 native cases remain UNRUN.',
    'source_geometry': 'Raw service still inherits original clock algorithms and only delegates retained session opener through captured original; original Store/Writer/financial math, caller budget, source/account restoration and normal clock estimate algorithms untouched. No provider credentials or new native grant.',
    'new_rules': 'Current source carries lessons37/38/39 for process interrupt outcome, trusted original method capture and non-idempotent Settings helper. Main coordination publication remains Root owner responsibility.',
    'limits': 'Source-only same-batch disposition. No imports/tests/native/source edits/probe replay by reviewer. Original13/parent native65 and backend-origin remedy current dependency qualification, market graph, S9/config-fees/prepared/default integration, whole x86/ARM/gates/train/verified merge/deployment/full phases5/6 remain OPEN. No component/source closure is phase acceptance.',
    'preserved_preparation': 'Initial helper refused exact-current-HEAD assertion because Root published docs-only175916 after e5. No artifact/readiness followed; exact reviewed e5 product/test pins and docs-only relation are explicitly qualified instead.',
}
for path, expected in proof['files'].items():
    assert sha((W / path).read_bytes()) == expected
assert git('diff', '--name-only', HEAD, 'HEAD').decode().splitlines() in ([], ['docs/HANDOFF.md'])
assert not git('status', '--porcelain').strip()
out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('REVIEW', str(out))
print('SHA256', sha(out.read_bytes()))
