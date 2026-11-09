from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = Path(__file__).parent
BASE = '773b8c329743dedbcea861eb483c9149f09c4fe3'
LEASE_HASH = '22daa538462cd5ac2f3f9b7a61fc876ab1944b99c117c78541d705120f3c9d3e'

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

lease = Q / 'ROOT_SOURCE_LEASE.json'
assert sha(lease.read_bytes()) == LEASE_HASH
assert subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=W, check=True, capture_output=True, text=True).stdout.strip() == BASE
assert not subprocess.run(['git', 'status', '--porcelain'], cwd=W, check=True, capture_output=True, text=True).stdout
source_paths = tuple(json.loads(lease.read_text(encoding='utf-8'))['nodes'])
preflight = {
    'assistant': '/root/e11_takeover', 'machine': 'win-naji',
    'time_utc': datetime.now(timezone.utc).isoformat(),
    'worktree': str(W), 'branch': 'codex/p5-native-contract-price', 'base': BASE,
    'lease': str(lease), 'lease_sha256': LEASE_HASH,
    'phase5_plan_sha256': sha((R / '.cache/p5-design/PLAN.md').read_bytes()),
    'phase4_plan_sha256': sha((R / '.cache/p4-design/PLAN.md').read_bytes()),
    'scope': 'Actual raw1m update.close PRICE scalar only, including forming. No closed decision/StageA/ATR/indicator/bar-history change, tape, new feed/API, age/default/policy or economic authority.',
    'source_before': {p: sha((W / p).read_bytes()) for p in source_paths if (W / p).exists()},
    'original_causal_path': [
        'parse_stream._kline_event validates x bool, interval/symbol and KlineBar; original E event_ms and c close retained.',
        'StreamFrame original receipt -> Receipt.from_frame, no handling-time stamp.',
        'MarketStateStore.apply_kline checks listing and invokes actual bound handler. APPLIED alone also occurs without handler, so it cannot mint scalar custody.',
        'CandleStore.on_kline checks tracked symbol/interval and original Candle.from_bar. Forming accepted slot is separate; closed acceptance is PutKind.ADDED/REPLACED under original _take_closed.',
        'Existing _SourceOperations captures actual registered owner, invocation, predecessor Root, stage/claim/consume/CAS, abort and end. Scalar must join this path, not a naked DATA object.',
    ],
    'planned_join': [
        'Internal ephemeral exact raw(event,receipt,candidate) held only inside original on_kline; no public evidence argument. New scalar hook only after original accepted forming/closed boundary.',
        'Separate SERIES key(symbol,CONTRACT_PRICE) and ONE concrete scalar update branch: cannot reopen original closed1m/history/recheck fence or claim a bar complete.',
        'Optional OwnedSeries.contract_price contains only immutable scalar+original event/reception/1m lineage. New branch reuses every already authenticated immutable closed-history field; no per-price deep clone/serialize.',
        'History/repair/reset/rebind/untrack invalidate retained live scalar without manufacturing live receipt. Duplicate/regressed/replayed events never renew timestamp.',
        'Defining-module original roles/MRO/C descriptors/Code/globals before new producer/reader lookup; actual Source/Hub/nativePaperClock/repository/lifetime equality, original root CAS. New consumer is borrowed DATA only.',
    ],
    'checks_and_limits': 'No imports/native/Docker. Current source statics/inverses/current pregate and Root integrated source review/native still OPEN. Known normal sync holder is live; status6471 pending, no override/mirror success inferred. Healtha117 unchanged/frozen; accepted38 result remains Root-coordinated.',
}
proof = Q / 'HANDLER_TO_SOURCE_PREFLIGHT_E11.json'
proof.write_text(json.dumps(preflight, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
(Q / 'HANDOFF_BEFORE_E11_CLAIM.md').write_bytes(raw)
text = raw.decode('utf-8')
summary_header = '## ملخص للمستخدم (Arabic summary for the user)'
now_header = '## Now (current entries only)'
board_header = '## Work board (claim before you start; one line per task; open tasks only)'
for heading in (summary_header, now_header, board_header):
    assert text.count(heading) == 1
summary = '- E11: بدأ تنفيذ مصدر سعر العقد من تحديث1m الأصلي كقيمة سعرية مستقلة، بمافيه التحديث الجاري؛ تبقى الشموع الجارية خارج القرارات والمؤشرات. الأصل773 والـlease22daa محفوظان، ولا مصدر جديد أو تغيير للمهلة/صلاحية التداول. الفحوص والقبول الفعلي باقية.'
now = 'E11 NATIVE CONTRACT PRICE SOURCE CLAIM: /root/e11_takeover / Root01a187fc / win-naji owns temporary codex/p5-native-contract-price from773b8c329743dedbcea861eb483c9149f09c4fe3 under main9316f1d71 ROOT_SOURCE_LEASE22daa538462cd5ac. Exact5source/conditionalONEscalarSERIESbranch/NEWwholetest nodes only; HANDLER_TO_SOURCE_PREFLIGHT_E11.json records originaldecoder/Receipt/acceptedhandler/actualSourceOps/CAS beforecode. Separate SERIES(symbol,CONTRACT_PRICE) cannotrepair closed1m decision-history scope. Same nativeSource/Hub/PaperClock/repository, defining-original descriptor+Code/globals first, retained rawE/Receipt/lifetime. No forming StageA/ATR/closedhistory, tape/newfeed/API/age/default/math/permission changes; no fullhistoryclone per rawtick. Source/static/currentPG/Rootreview/native OPEN; Docker/routerRootonly. Currenthealtha117 remainsfrozen and actual38 boundedcontrols ownedRoot; no phaseclosure. NEXT: implement exact retained scalar producer/consumer and genuine controls withinlease; preserve all legacy algorithms.'
row = '| P5 native raw1m contract-price publication | E11 /root/e11_takeover / Root review+native / win-naji | CLAIMED source-only from773, lease22daa538462cd5ac, preflight HANDLER_TO_SOURCE_PREFLIGHT_E11.json. Actual raw forming/closed PRICE scalar via registered native handler/SourceOps, separate CONTRACT_PRICE scope, immutable closed-history reuse; no decision bars/age/API/economic grant. Source/checks/native/whole5/6 OPEN. |'
text = text.replace(summary_header, summary_header + '\n\n' + summary, 1)
text = text.replace(now_header, now_header + '\n\n' + now, 1)
start = text.index(board_header)
tail = text[start:]
lines = tail.splitlines(keepends=True)
separator = next(i for i, line in enumerate(lines) if line.lstrip().startswith('|---'))
lines.insert(separator + 1, row + '\n')
text = text[:start] + ''.join(lines)
hf.write_text(text, encoding='utf-8', newline='')
print(json.dumps({'proof': str(proof), 'sha256': sha(proof.read_bytes()), 'head_before': BASE, 'claim_only': True}, indent=2))
