import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
SOURCE = '444a8d1f9da56eb0cba3739685841fcaf7c4d7ad'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

out = Q / 'POST_REMEDY_PREGATE_DOC_CHECKPOINT.json'
assert not out.exists()
assert git('rev-parse', 'HEAD').decode().strip() == SOURCE
assert not git('status', '--porcelain')
receipt_path = Q / 'PRE_GATE_AFTER_GETTER_REMEDY_RECEIPT.json'
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['exit'] == 0
assert receipt['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert receipt['before']['head'] == SOURCE == receipt['after']['head']
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover SAMEtask; measured hot-getter remedy SOURCE444a8d1 CLEAN/PUSHED after actual original823 diagnosticRED1 line301 heldWriter/watchdog2s cause. Only NativeMarketPlans ctor/private_reader retains actual _core+generation under original SHORT _lifetime and checks trusted original generation-current/sameactual financial owner/Clock/Writer.closed metadata; runtime.py/Writer/otherproducts/readonly projection/staged/factory remainEXACT. Original causaltestaf52/2s/20k/assertions/cleanup EXACT. Ruff/format/strictmypy1/taskimport32 GREEN; DEFAULT current-main pregate on clean444 nowGREEN, source/tree/index2498/currentbase9b2e/tool632c held beforeAFTER; receipt6a1aa5f5/log4b7df83f in pregate-remedy-v1. Printed all-owner148 affected command saved PRINTED_ALL_OWNER_AFFECTED_LEG_AFTER_GETTER_REMEDY.txt; required affected leg and postfix causal remainUNRUN, Root samebatch source review pending. No postnative while ClaudeTRAIN7 exclusive; RootDocker/router0. Original7/4RED/static91b1/actualcause/source42be/refutedbed preserved; no replay1325/metadata4. Next Root review then coordinated actual postfix selector and required148 scope after exclusive release; ARM/whole/train/merge/deploy/full5/6 OPEN.')
for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
prefix = '- كُتب إصلاح فحص المالك بعد إثبات السبب فعليًا،'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- إصلاح تعليق فحص المالك محفوظ، وفحص التجهيز الافتراضي نجح على مصدر نظيف وثابت. الاختبار السببي ومهلته وحجمه لم تتغير. باقي مراجعة المصدر والتشغيل بعد الإصلاح وفحص النطاق المتأثر؛ التشغيل ينتظر انتهاء تشغيل كلاودي الحصري، وإغلاق ٥ و٦ ما زال مفتوحًا.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: record clean measured-owner remedy pregate and remaining native turn'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
assert git('diff', '--name-only', SOURCE, head).decode().splitlines() == ['docs/HANDOFF.md']
assert not git('status', '--porcelain')
assert git('rev-parse', 'origin/codex/p5-native-query-publication').decode().strip() == head
record = {'utc': datetime.now(timezone.utc).isoformat(), 'checkpoint_head': head, 'source_static_head': SOURCE, 'source_static_receipt_sha256': sha(receipt_path.read_bytes()), 'delta_from_static_head': ['docs/HANDOFF.md'], 'source_tests_config_packages_grants_pins': 'ALL BYTE EXACT FROM CLEAN STATIC444', 'working_tree': 'CLEAN', 'pushed': True, 'postfix_native': 'UNRUN', 'all_owner148': 'UNRUN', 'independent_review': 'PENDING_ROOT', 'native_turn': 'ClaudeTRAIN7 exclusive / Root0', 'phase5_6': 'OPEN', 'selector': 'tests/unit/service/test_runtime_inputs.py::test_real_clock_predispatch_owner_check_keeps_loop_live_while_full_writer_is_held', 'next': 'Root same-batch source review, then coordinate actual post-remedy causal selector and printed all-owner affected leg only after exclusive native release.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print('CHECKPOINT', head)
print('PROOF', sha(out.read_bytes()))
