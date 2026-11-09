from pathlib import Path
from datetime import UTC, datetime
import ast
import copy
import hashlib
import json
import subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-primary-journal'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
J = Q / 'native-paper-entry-preflight-v1/machine-journal-v1'
N = Q / 'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
D = J / 'model-immutable-fixture-v1'
D.mkdir(exist_ok=True)
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p, data):
    p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
f = 'tests/unit/risk/test_native_paper_journal_kernel.py'
before = git(W, 'show', 'dbe46842bc0cdd140511a66fdea396d096869570:' + f)
old_ast = ast.parse(before)
new_ast = ast.parse((W / f).read_text(encoding='utf-8'))
inverse = copy.deepcopy(new_ast)
inverse.body = [n for n in inverse.body if not (isinstance(n, ast.ImportFrom) and n.module == 'functools')]
helper = next(n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == '_journal_data')
assert len(helper.decorator_list) == 1 and ast.unparse(helper.decorator_list.pop()) == 'lru_cache(maxsize=1)'
assert ast.dump(inverse, include_attributes=False) == ast.dump(old_ast, include_attributes=False)
assert not any(x in before for x in ('object.__setattr__', 'setattr(', '__dict__', 'monkeypatch', 'setitem'))
assert git(W, 'diff', '--name-only') == f
proof = {'grade': 'TEST_ONLY_IMMUTABLE_MODEL_FIXTURE_REUSE_STATIC_GREEN_NATIVE5_UNRUN', 'base': 'dbe46842bc0cdd140511a66fdea396d096869570', 'test_sha256': sha(W / f), 'whole_module_AST_inverse_exact': True, 'all5_test_bodies_oracles_and_original_helper_body_exact': True, 'only_changes': 'functools.lru_cache import and maxsize1 decorator on zero-argument MODEL _journal_data, explanatory comment', 'safety': 'Inspected all original5testbodies: pure replace/replay, no setattr/namespace/monkeypatch/mutable donor operations. Returned original Root, machine snapshot, dispatch and order are immutable model data. Root Clock sibling is frozen _OwnedClock(source VenueId, ClockOffsetSnapshot), not live Clock/Task/Runtime/Store/issuer. Same genuine original P4 calculation runs on first call; no new receipt/approval fabricated.', 'product': 'All src files unchanged; original financial/math/authority/deadline paths exactdbe.', 'statics': 'Actual Tool Ruff check PASS, format unchanged, strict mypy1 PASS at exit0; module AST checked independently against frozen dbe. Current defaultPG separate next.', 'native': 'OriginalfirstTX2model1 actualPASS retained; originalwholeinterrupted541.83s/fiveincomplete. Run onlyremaining5 aftercurrentPG; no fresh6/productionperformance/phase clearance.'}
save(D / 'SOURCE_PROOF.json', proof)
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
h = W / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
line = f'ROOT / win-naji CURRENT JOURNAL_MODEL_IMMUTABLE_FIXTURE_STATIC_GREEN_NATIVE5_UNRUN. Sourceproof{sha(D / "SOURCE_PROOF.json")}: original _journal_data zeroargument MODEL result cached maxsize1 withinprocess, originalgenuineP4 executesfirstcall, originalhelper/all5testbodies+oracles WHOLE_AST inverse exact/productallbytesdbe. ActualRuff/format/strictmypy1GREEN. No nativeRuntime/Store/Task/Clock/permission cache or budget change; modelRoot.clock frozenmetadataonly. OriginalnativeTX2model1PASS retained/whole541.83s interrupted/fiveincomplete. CurrentdefaultPG thenonlyremaining5; Source/actualENTRY/economics/default/fullphase stillOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, s in enumerate(lines):
    if s.startswith('| P5 native PAPER retained-known ENTRY physical publication |'):
        lines[i] = '| P5 native PAPER retained-known ENTRY physical publication | RootMODELfixture / UIDactor+economic / win-naji; SAME164 supplier | MODELonly maxsize1 immutablefixture reuse source/static1GREEN, originalhelper+all5oracles/productdbe exact. OriginalTX2model1PASS +wholeinterruption541.83s/fiveincomplete retained; currentPG thenonlyremaining5. Actualactor service8/custody/new9, economic/ACK-fill/reopen/default/gates/merge/deploy/fullphase separateOPEN. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(W, 'add', f, 'docs/HANDOFF.md')
print(git(W, 'commit', '-m', 'Reuse immutable original P4 model data across journal controls'), flush=True)
head = git(W, 'rev-parse', 'HEAD')
assert not git(W, 'diff', '--name-only', 'dbe46842bc0cdd140511a66fdea396d096869570', head, '--', 'src')
print(git(W, 'push', 'origin', 'HEAD'), flush=True)
rp = R / '.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-CCD-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = R / '.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-CCD-ARM.router.log'
save(N / 'ROOT_N1_SEED_NO_SEND_RED.json', {'grade': 'ACTUAL_SEED_ENGINE_RETURNED_BEFORE_MONITORED_WRITE', 'receipt_sha256': sha(rp), 'raw_sha256': sha(raw), 'cause': 'Exact CCD first case DIDNOTRAISE CancelledError at monitored original Paper write; Engine returned before that callback. Return/codes/timings not yet captured, no deadline/performance cause claimed. Recon owns failure-only result/phase diagnostic and exact Rule4 functionalcaller analysis; original1s/30s/predicate retained until disposition.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
line = f'ANSWER {stamp} TO UID/E11/RECON/CLAUDE/ROOT: Root immutableMODEL fixture source{head} committed/pushed, SOURCE_PROOF SHA{sha(D / "SOURCE_PROOF.json")}; allproductdbe/helperbody/5oracles exact, maxsize1 MODEL-only reuse/statics1GREEN, currentPGSTARTING thenonlyremaining5. OriginalTX2model1 actualPASS/wholeinterruption retained, no productionperfwaiver. CCD realclockN1 actualRED1/CLEAN30.92s before originalmonitoredwrite, ROOT_N1_SEED_NO_SEND_RED SHA{sha(N / "ROOT_N1_SEED_NO_SEND_RED.json")}; actualEngine return/codesunknown, Recon boundeddiagnostic active/no guesseddeadlinecause. Mirror E11 Ruffrestricted-select/RUF100 recovery lesson into canonicalAGENTS23; originalbadbytes/recoveryproof kept, no source-ready/native claim. Source/actualPAPER/Storehealth38bounded/SI9benchleaf/default/gates/merge/deploy/full5/6OPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, s in enumerate(lines):
    if s.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Reconseeddiagnostic / Rootnative / win-naji; PR156DRAFT | ActualCCD N1 setupRED1/CLEAN30.92s: Engine returned before monitoredoriginalwrite/DIDNOTRAISE. OriginalClockhelper fixed/PG160held; actualreturnedcodes/timing unknown, boundedfailure diagnostic active. No inferredbudgetcause, original1s/30s/all116/product4404 preserved; Source/scale/hostile/default/phaseOPEN. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'AGENTS.md', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Preserve real-clock seed failure and publish Ruff recovery lesson'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
save(D / 'FROZEN.json', {'head': head, 'worktree': str(W), 'source_proof_sha256': sha(D / 'SOURCE_PROOF.json'), 'test_sha256': sha(W / f)})
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '.cache/integration/run_root_current_pregate.py'), str(W), str(D / 'pg'), head, 'ROOT-MODEL-FIXTURE-CACHE'], cwd=R, check=True)
