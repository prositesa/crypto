import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
BASE = '6523861e2e2dac5ce0fd9d13769c4e5f1fce9d69'
PATH = 'src/trader/sys/service/runtime_inputs.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert git('diff', '--name-only').decode().splitlines() == [PATH]
out = Q / 'METADATA_GETTER_REMEDY_SOURCE_PROOF.json'
assert not out.exists()
before = git('show', BASE + ':' + PATH).decode('utf-8')
after = (W / PATH).read_text(encoding='utf-8')
block = '''        self._dispatch_owner: WriterThread | None = None
        self._dispatch_generation: object | None = None
        store = self._dispatch_store
        if store is not None:
            if type(store) is not ExecutionStoreRuntime:
                raise TypeError("NATIVE_DISPATCH_STORE_OWNER_REQUIRED")
            # This original short lock protects lifetime fields only. Actual
            # SQL custody stays at the original Writer/FULL publication boundary.
            with store._lifetime:
                owner, generation = store._core, store._generation
                if (
                    owner is None
                    or generation is None
                    or owner is not bundle.financial._store.owner
                    or owner.closed
                    or not _DISPATCH_STORE_CURRENT(store, owner, generation, self._clock)
                ):
                    raise TypeError("NATIVE_DISPATCH_STORE_OWNER_REQUIRED")
                self._dispatch_owner, self._dispatch_generation = owner, generation
'''
old_condition = '            or projection._store.core_writer is not self._bundle.financial._store.owner\n'
new_condition = '''            or owner is None
            or generation is None
            or owner is not self._bundle.financial._store.owner
            or owner.closed
            or not _DISPATCH_STORE_CURRENT(projection._store, owner, generation, self._clock)
'''
inverse = after
for added in ('    from trader.store.writer_thread import WriterThread\n', '_DISPATCH_STORE_CURRENT = ExecutionStoreRuntime._generation_current\n', block, '        owner, generation = self._dispatch_owner, self._dispatch_generation\n'):
    assert inverse.count(added) == 1
    inverse = inverse.replace(added, '', 1)
assert inverse.count(new_condition) == 1
inverse = inverse.replace(new_condition, old_condition, 1)
assert ast.dump(ast.parse(inverse)) == ast.dump(ast.parse(before))
for path in ('src/trader/store/runtime.py', 'src/trader/store/writer_thread.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py'):
    assert (W / path).read_bytes() == git('show', BASE + ':' + path)
assert sha((W / 'tests/unit/service/test_runtime_inputs.py').read_bytes()) == 'af52f2ebaad9835a5ceea6b0ec7f6249da7024edd58b2971b1e6a0e1c76198f7'
hardening = [p for p in git('ls-files', 'tests/hardening').decode().splitlines() if (W / p).is_file()]
assert all((W / p).read_bytes() == git('show', BASE + ':' + p) for p in hardening)
input_paths = ('src/trader/store/runtime.py', 'src/trader/store/writer_thread.py', 'src/trader/risk/durable_repository.py', 'src/trader/admin/ctl/clock_service.py', 'src/trader/sys/service/binance_capabilities.py', 'src/trader/sys/service/runtime_config.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py')
pins = {p: sha((W / p).read_bytes()) for p in input_paths}
assert pins['src/trader/risk/durable_repository.py'] == '42be6a09b8aa9748d2bafba8bc69ef4d45000d58a66eb1376bf5afa2993b611a'
environment = dict(os.environ)
environment['PYTHONPATH'] = str(W / 'src')
checks = []
commands = [
    [str(R / '.venv/Scripts/python.exe'), '-B', '-c', 'import trader; print(trader.__file__)'],
    [str(R / '.venv/Scripts/lint-imports.exe'), '--no-cache', '--no-logo'],
]
for index, command in enumerate(commands):
    run = subprocess.run(command, cwd=W, env=environment, capture_output=True, text=True, encoding='utf-8', errors='replace')
    checks.append({'argv': command, 'exit': run.returncode, 'output': run.stdout + run.stderr, 'task_source': environment['PYTHONPATH']})
    (Q / 'METADATA_GETTER_IMPORT_CHECKS.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
    if run.returncode:
        raise SystemExit(run.returncode)
    if index == 0:
        assert Path(run.stdout.strip()).resolve() == (W / 'src/trader/__init__.py').resolve()
record = {'state': 'MEASURED_HOT_GETTER_METADATA_REMEDY_SOURCE_WIP_STATICS_GREEN_NATIVE_POST_UNRUN', 'base': BASE, 'source_sha256': sha((W / PATH).read_bytes()), 'actual_before_cause': 'Root diagnostic823 expected1FAIL21.73s x86Py3148 line301/Core owner check waited on held Writer,2s subjectwatchdog actualheldFULL/realClock20k; source receipt +original raw preserved in ACTUAL_GETTER_CAUSE_AND_REMEDY_CLAIM.json.', 'repair': 'Retain same actual Store core owner and opaque generation under original short _lifetime at genuine constructor. Trusted module-init captured original _generation_current checks exact original runtime generation/owner/Clock; same financial owner and original Writer.closed O1 metadata remain required. Hot private reader no longer calls legacy runtime.core_writer or waits on Writer. No I/O under lifetime lock, new worker, runtime.py/schema/policy/financial change or weaker final FULL/custody.', 'inverse_whole_module': 'Exact after removing only typing import/original function constant/constructor capture block/hot locals and replacing new metadata predicates with old single legacy getter comparison. All other NativeMarketPlans input/origin/capture/retirement methods, whole projection/staged/factory/read-only nodes exact.', 'unchanged_runtime_writer_and_other_products': True, 'unchanged_causal_test_sha256': 'af52f2ebaad9835a5ceea6b0ec7f6249da7024edd58b2971b1e6a0e1c76198f7', 'causal_test_limits': 'Original2s watchdog/20k/audits/assertions/cleanup/functional waits EXACT. Postfix native UNRUN; no claim fail-before/pass-after complete.', 'current_input_sha256': pins, 'hardening_inputs': {'files_exact': len(hardening), 'literal_source_references': 'No hardening .py/.json contains runtime_inputs/NativeMarketPlans/private_dispatch_reader/core_writer; no source function moved/renamed/split or catalogue row altered. Original premove1325 remains historical; no replay or H1-H5 GREEN claim.'}, 'statics': 'Actual tool6c98e5 Ruff check/format and strictmypy1 GREEN; actual task-origin/import32 checks saved separately, no test/Store import execution.', 'known_lesson': 'Existing no-I/O native metadata/actual consumed-path lessons14/20/29 apply; AGENTS is shared Root-owned and not edited in this narrow lease.', 'next': 'Clean source WIP commit with current HANDOFF then default current-main pregate and independent same-batch source review. No postnative while exclusiveTRAIN7; full148 affected/ARM/whole/train/deploy/full5/6 OPEN.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover SAMEtask; SOURCE remedy authored AFTER actual823 diagnosticRED1 line301 heldWriter/watchdog2s cause (raw/source receipt retained). Only NativeMarketPlans ctor/private_reader captures real _core+opaque_generation under original SHORT _lifetime, then trusted original generation-current +sameactual financial owner/Clock/Writer.closed metadata; no legacy getter/Writer wait on hot reader. runtime.py/Writer/otherproducts/whole readonly projection/staged/factory and all other moduleAST inverseEXACT. Causaltestaf52/2s/20k/assertions/cleanup EXACT, postfixnativeUNRUN. Ruff/format/strictmypy1 +actualtask import32GREEN; currentinputs pinned/metadata42be held/no bed merge/replay4, hardening files exact/no move/no1325replay. Evidence pregate-remedy-v1/METADATA_GETTER_REMEDY_SOURCE_PROOF.json. Next clean sourceWIPcommit/current defaultpregate/Root samebatch source review; no postnative under exclusiveTRAIN7. Original7/4RED/defaultstatic91b1 and diagnosticRED preserved; full148affected/ARM/whole/merge/phaseOPEN.')
for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
prefix = '- فحص التجهيز الافتراضي ناجح، والتشغيل السببي الفعلي أثبت'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- كُتب إصلاح فحص المالك بعد إثبات السبب فعليًا، وأصبح يتحقق من عمر المالك ببياناته الأصلية دون انتظار الكاتب. الاختبار ومهلته وحجمه لم تتغير، وفحوص التنسيق والأنواع والاستيراد ناجحة؛ فحص المصدر والتشغيل بعد الإصلاح ما زالا باقيين.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', PATH, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'fix: remove measured held-Writer wait from native owner metadata check'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
(Q / 'METADATA_GETTER_REMEDY_SOURCE_COMMIT.json').write_text(json.dumps({'head': head, 'proof_sha256': sha(out.read_bytes()), 'source_sha256': record['source_sha256'], 'postfix_native': 'UNRUN'}, indent=2) + '\n', encoding='utf-8')
print('SOURCE', head)
print('PROOF', sha(out.read_bytes()))
