from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
P = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/fixture-correction-v2-read-bounds'
receipt = P / 'native-peer-driver-v5-functional/P5-E2-NATIVE-PEER5-FUNCTIONAL-C942/result.json'
result = json.loads(receipt.read_text(encoding='utf-8'))
assert result['head'] == 'c942a6bbcdee5e11a83fc4a178d4e5a74a1b0981'
assert result['raw_sha256'] == '4774cb28dbe4e18690ecf9fac273298b0b2576efdeb1c30049ce279a6d8ae348'
assert result['native']['steps']['run']['exit'] == 1 and result['reports'] == []
assert result['checks']['source_after'] and result['checks']['owned_containers_after'] == '' and not result['timed_out']

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def sha(data):
    return hashlib.sha256(data).hexdigest()

pins = {}
for path in ['src/trader/store/repos/risk_publication.py', 'src/trader/store/repos/execution.py', 'src/trader/store/journal_db.py', 'src/trader/store/writer_thread.py']:
    pins[path] = sha(git('show', result['head'] + ':' + path))
text = git('show', result['head'] + ':src/trader/store/repos/risk_publication.py').decode('utf-8')
tree = ast.parse(text)
publish = next(x for x in ast.walk(tree) if isinstance(x, ast.FunctionDef) and x.name == 'publish_entry')
uses = sorted({x.func.attr for x in ast.walk(publish) if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and isinstance(x.func.value, ast.Name) and x.func.value.id == 'intents'})
assert uses == ['receive_pending', 'tx1_pending', 'verdict_pending']
disposition = {
    'status': 'BOUNDED_STATIC_TIMEOUT_CONCERN_DISPOSITION_NOT_NATIVE_ACCEPTANCE',
    'source': result['head'], 'pins': pins,
    'concern': 'IntentRepository(original_writer, timeout_ms=500) at publish_entry',
    'actual_direct_uses': uses,
    'trace': 'All three are pending operations on the already-owned WriterConnection. tx1_pending uses journal.initial_order and reserve_pending, neither consumes DbJournal._io/Future wait. Outer original_writer.call(write) has no wait_timeout and is owned by retained native publication.',
    'conclusion': 'That literal is not a functional500 caller-wait in this exact path. Do not speculatively raise product budgets or attribute peer setupRED to it. Genuine default factory input propagation remains separately open.',
    'method': 'Root read complete receive_pending/verdict_pending/tx1_pending and reserve_pending; no imports, tests or product edits.'
}
out = P / 'ROOT_PENDING_INTENT_TIMEOUT_DISPOSITION.json'
assert not out.exists()
out.write_text(json.dumps(disposition, indent=2) + '\n', encoding='utf-8')
helper = runpy.run_path(str(ROOT / '.cache/continuation-20261024/record_terminal_20261105.py'), run_name='helper')
head = git('rev-parse', 'HEAD').decode('utf-8').strip()
main = helper['update'](ROOT, head, 'docs: preserve peer setup failure and claim exact fixture repair', [
    ('- **P5 native E2 persisted order machine CURRENT', '- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / win-naji; PR134 DRAFT):** Corrected functional wait source c942 and fixed driver342b2ade passed Root independent source/delta review; product658 and assertions610 held, all actual machine reads remain500. FIRST native peer attempt now has an actual setup RED, raw4774cb28. The first async case enters native_machine_risk, whose genuine clock probe calls asyncio.run inside the already-running loop. It stops before the first case body/report; zero qualified cases, remaining four uncollected. This is not a database timeout or five product failures. Full2149 source/ZIP b413314c/image and owned-container removal held; original raw/result stay preserved. P6 owns the precise whole-peer-fixture remedy: establish the same real synchronous fixture/probe before the one async scenario, keep it alive through peer/socket cleanup, and preserve assertions, payloads, clock and product bytes. Root will review the coherent delta before the previously unexecuted five. Existing native500 timeout concern in pending IntentRepository was traced: only already-owned pending calls consume that facade, not DbJournal._io or a Future wait; ROOT_PENDING_INTENT_TIMEOUT_DISPOSITION.json records the bounded static disposition, no budget change. Prior E8 eight and HYG2 six passes remain reused. Default production Clock/PlanInputs/SYSTEMALGO/registry/factory, full gates, verified main merge and deployment remain open.'),
    ('| P5 native E2 persisted order machine |', '| P5 native E2 persisted order machine | Root01a187fc / P6 successor / win-naji; PR134 DRAFT | FIRST peer setup RED before any case: nested asyncio.run in genuine fixture probe, raw4774cb28. Source/image/cleanup held. P6 owns synchronous fixture lifetime correction; zero qualified cases and remaining4 uncollected. Review/native5/factory/full acceptance remain open. |'),
], '- ROOT أُغلقت المراجعة البرمجية لإصلاح قراءة الإدارة بعد نجاح ١١٣ حالة. فحص اتصال الأوامر توقف في تجهيز أول حالة بسبب حلقة async متداخلة؛ أُسند التصحيح لصاحبه وحُفظ الإخفاق، والمرحلتان ما زالتا مفتوحتين.', cleanup_root_summaries=True)

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before = memory.read_bytes()
assert sha(before) == '1ea064f1b44d600905580e5c05c8247afa1a01dac6732c1a8a377c5762d34789'
marker = 'Historical checkpoint follows; newer HANDOFF/source wins.'
front, tail = before.decode('utf-8').split(marker, 1)
lines = front.splitlines()
replacements = {
    '- Claude owns Bybit B2/B3.': '- Claude owns Bybit B2/B3; train4 PR137/138 are now verified merged (PR102 included per GitHub). No Root edits to Bybit recon_reads.py/user_stream.py/key_reads.py. MV23 stays Root-owned.',
    '- H5 PR133 current catalogue407:': '- H5 PR133 catalogue407 is now verified MERGED bbc99764d through train4, with original incomplete ARM receipt limitations still historical. Current train4 full A/B49806 plus approved skip and native4146 GREEN qualify that train; full P5/mutation inventory debt remains. Train5 harness anchors were separately repaired and reviewed by Claude, affectedA/B1926; carrier dc3e7f6ee whole gate is running, not merged.',
    '- PR134 parent integration': '- PR134 functional-wait correction c942 follows ordinaryPR139 merge668b29. Root fixture/driver342b2ade delta CLOSED0, product658/asserts610 held, all four actual machine read calls500 (three corrected dynamic inputs). FIRST native peer attempt reached setupRED4774cb28: asyncio.run genuine clock probe inside runningloop, no case report/zeroqualified; remaining4 uncollected. Full2149/ZIPb413314c/image/cleanup held. P6 owns exact same-directory synchronous fixture lifetime correction, preserving probe/oracles; root reviews delta before previously unexecuted5. Oldqueue canceledUNRUN and oldE8/HYG2 passes remain preserved. Pending IntentRepository500 is not a Futurewait in this exact pending-only path; ROOT_PENDING_INTENT_TIMEOUT_DISPOSITION.json, no product budget increase.',
    '- Current main79da7d06': '- Current main' + main[:9] + ' records PR141 source-review closure/current113 PASS and PR134 actual setupRED. Train4 is verified merged atb92c03a3d; Claude carrier train5R dc3e7f6ee whole gate and original train5-arm remain active. No Root per-PR MERGE_ACK exists. Read current HANDOFF before edits; it overrides this checkpoint.',
    '- E11 remains ACTIVE on codex/p6-private-vault-migration-source.': '- E11 source33e1f672 is frozen on DraftPR142 with new48 ordinary/oldIMAGE9 and three manual Root seams UNRUN. UID is performing ONE independent integrated source review. Confirmed findings so far: two manual helper constructor watchdog inputs, complete-helper encrypted backup directory inventory, eight old IMAGE fixture API prerequisites, and production post-waitpid cleanup-error stale Runtime numeric PID authority. E11 owns coherent fixes after review; no source/native acceptance. Original33e1 and queuedUNRUN/index-gap evidence retained. Root fixed-purpose driver review is next. Actual product stat-only /data1000:1000 mode750 and absent/data/state is still a real planned L9 Root-owned layout deployment prerequisite, never auto-adopt/chown.',
    '- Actual train6 admin regression is now reproduced:': '- PR141 original20k SystemClock service regression remains reproducedFAILdcf0dbf5. Remedy604802c97 passes currentaffected113 including real20k nested same-writer service; raw a3e9b429, full2165/ZIP2039023/source/image/cleanup held. Earlierbe0 new10PASSb417a32f retained, not replayed. Root whole four-production/four-test integrated independent review CLOSED0, nested-work-depth issue fixed. Exact bounded source released to Claude train6 integration, not MERGE_ACK; ARM/currentinput architecture/wholegate/independent socketTimeout/mainmerge/fullphase still open. PR141 inherits unmerged train6,77-file PR scope does not mean77 newly authored files.',
}
for prefix, replacement in replacements.items():
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1, (prefix, hits)
    lines[hits[0]] = replacement
backup = ROOT / '.cache/continuation-20261024/shared-memory-current-20261106' / ('project_pr-workflow-before-' + sha(before) + '.md')
if backup.exists():
    assert backup.read_bytes() == before
else:
    backup.write_bytes(before)
after = ('\n'.join(lines).rstrip() + '\n\n' + marker + tail).encode('utf-8')
assert memory.read_bytes() == before
memory.write_bytes(after)
assert memory.read_text(encoding='utf-8').split(marker, 1)[1] == tail
record = {'main': main, 'peer_result_sha256': sha(receipt.read_bytes()), 'memory_before': sha(before), 'memory_after': sha(after), 'historical_tail_exact': True, 'memory_mirror_confirmed': False}
(P / 'ROOT_SETUP_RED_AND_MEMORY_RECORD.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record, indent=2))
