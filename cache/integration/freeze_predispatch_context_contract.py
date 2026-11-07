from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/order-absence-preflight'
proposal = Q / 'UID_CURRENT_READER_CURSOR_AND_ORIGIN_V2_PREFLIGHT.json'
assert hashlib.sha256(proposal.read_bytes()).hexdigest() == 'acf1ecbffcab4f74d365d2b403b5d41e9b898b9e76ea55472cae4a00b0bb1a57'
assert hashlib.sha256((R / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest() == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
original = subprocess.check_output(['git', 'show', 'b626096b38dbdcd3af238d9e76c4754ac59c4133:src/trader/sys/service/runtime_inputs.py'], cwd=R)
assert hashlib.sha256(original).hexdigest() == '4fd989bf93cc82a6a236ed5bf5aa5e361a226ec9e245d71b3ac8a3b79bb13a3c'
paths = ['src/trader/sys/service/runtime_inputs.py', 'src/trader/sys/service/order_records.py', 'src/trader/store/repos/order_machine.py', 'tests/unit/service/test_runtime_inputs.py', 'tests/unit/service/test_order_records.py', 'tests/unit/store/test_order_machine.py']
contract = {
    'status': 'ROOT_ENGINEERING_ABI_FROZEN_SOURCE_CLAIM_REQUIRED',
    'proposal_sha256': hashlib.sha256(proposal.read_bytes()).hexdigest(),
    'plan': 'P5 a370c679 E2/E3/E13/E17 and AM5; SQL/private READ only, no signing/venue-write/activation expansion',
    'owner': 'E11 same existing task branch, Root review; explicit UID b626 node release, P6 Source separate',
    'paths': paths,
    'runtime_nodes': 'NativeMarketPlans constructor/inputs/origin retention +RuntimeInputs.execution_inputs exact same verified projection/read-owner injection only; other projection/staged/factory/finisher nodes readonly',
    'origin_format': 'trader.native-plan-origin.v2',
    'origin_closed_fields': ['format', 'approval_json', 'spec_json', 'facts_json', 'request_json', 'record_json', 'read_context_json'],
    'legacy': 'v1 exact6/bytes/meaning remain; historical None never retrofilled and remains absence-ineligible. New actual LIVE runtime path genuine v2 or unavailable, never fakezero/v1 fallback to hide missing source.',
    'context_format': 'trader.native-dispatch-read-context.v1',
    'context_closed_fields': ['format', 'dispatch_key', 'request_sha256', 'boot_id', 'position_json', 'fills_cursor', 'fills_until_ms', 'pre_fill_ids', 'position_received_mono_ns', 'fills_received_mono_ns', 'position_result_sha256', 'fills_result_sha256'],
    'binding': 'Original canonical dispatch-key/request; same original Task/Store/Clock/config/scope/key/deadline. Selected exact actual native position and sorted actual unique per-key fill IDs, actual complete response hashes incl classification. DATA/hash/constructor is not custody: actual issued/registered opaque context retained, once native-consumed or genuinely physically retired.',
    'reader': 'SAME verified actor-book NativeBinanceProjection._reads; existing _check_reader before/after awaits unchanged. No donated reader shape/VenueSources/bootstrap.reads readiness. Consume original once-only position_facts synchronously immediately after actual response, before next await. Do not steal active Recon context; actual unavailable/unsafe lifetime requires exact new producer claim, not a bypass.',
    'window': 'Use original owned bundle.exchange_time.signing_timestamp_ms() READ-WINDOW lower bound captured ONCE before first private await; after successful position response sample SAME usable original provider once for explicit requested upper endpoint. Require upper>=lower/current usable graph/original deadline; otherwise refuse, no retry/renewal/default. fills_cursor is canonical exact requested startTime in MILLISECONDS; retain actual same start/end/request/result/mono/boot. It is not a signing receipt or send horizon.',
    'later_absence': 'Genuine exact per-order stored-cursor queries/sidecar required. Never relabel merged min cursor as actual per-key coverage, or infer ABSENT from HISTORY_CLEAR/position absence. Original O17/foreignboot/expiry/quarantine/financial predicates unchanged.',
    'storage': 'Existing SAME TX1 original origin audit/baseline/financial link, no companion/schema/fsync. Existing origin verifier does full prefix work; no bounded/O(1) claim.',
    'native': 'UNRUN and no target/private calls or new Docker until Claude TRAIN6E release/current source qualification; d7 prior18 archive/caller retained nondispatchable on changed doc/source head.',
}
(Q / 'ROOT_PREDISPATCH_CONTEXT_CONTRACT.json').write_text(json.dumps(contract, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
status = ('Root froze acf1ecbf proposal as ROOT_PREDISPATCH_CONTEXT_CONTRACT.json after explicit UID b626 runtime_inputs4fd989bf node release. E11 owns exact6 existing files: plans ctor/inputs/origin retention+execution_inputs injection, order_records, order_machine, whole3 tests; other projection/staged/factory/reader/Source nodes readonly. Versioned CLOSED7 originv2 adds read_context_json, v1 exact6/legacyNone unchanged. CLOSED12 context binds actual position/fill response hashes, original received mono/boot, exact requested start/end MS, original canonical key/request and actual native once-issued registered Task/owner context; body/hash never authority. Original owned signing_timestamp_ms lowerbound is READ-WINDOW DATA once before reads; upper sampled once after actual position response with same provider/original deadline, no default/renewal/actual signing receipt. New LIVE runtime true context/v2 or unavailable, no fakezero/retrofill/steal active Recon context. SameTX1 audit/baseline, no schema/companion, no O(1) claim. Exact per-order ABSENT reads/sidecar and intentFAILED/quarantine/SYSTEM/PAPER/multivenue remain full5/6 OPEN. Source/static implementation authorized after E11 claim/ordinary coherent b626 integration; native/Docker HOLD under TRAIN6E, oldd7 archive18 nondispatchable until current-head/input qualification.')
i = lines.index('## Now (current entries only)')
lines.insert(i + 2, '- **ROOT/E11 native pre-dispatch context CURRENT:** ' + status)
i = next(i for i, x in enumerate(lines) if x.startswith('| Native QUERY order/fill pending producer |'))
lines.insert(i + 1, '| Native pre-dispatch read context and audited baseline | E11 author / Root ABI+review / UID exact node release / win-naji | ' + status + ' |')
i = next(i for i, x in enumerate(lines) if x.startswith('- **ROOT immediate producer/consumer coordination CURRENT:**'))
stamp = datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
lines.insert(i + 2, 'ANSWER ' + stamp + ' TO CLAUDE: All Root producers continue source/statics, slots0/no new Docker/native. QUERY complete-evidence finding remedied/reviewed d7 (18+9UNRUN), P6 full callback wiring proceeds, UID physical receipt/work-auth fixes proceed before native47. Actual ABSENT upstream gap is immutable None pre-dispatch position/cursor, not an existing producer; Root froze precise6file genuine read-context/originv2 goal for E11 after UID exact node release, never fakezero/retrofill/copy selector or use merged-min cursor as per-key coverage. No later-phase expansion/default/full5/6 acceptance. TRAIN6E whole/source receipt remains immediate per-head merge-ACK trigger; current native1449 already accepted without replay.')
summary = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(summary + 2, '- ثُبّت عقد سياق القراءة الحقيقي قبل الإرسال لدى E11 بعد تسليم UID نقاط الربط؛ يحفظه مع نفس معاملة البداية دون تخمين أو تعديل الصفوف القديمة. مسار غياب الأوامر الكامل والمنتجون الآخرون ما زالوا مفتوحين.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: freeze genuine pre-dispatch context ABI and disjoint ownership'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
