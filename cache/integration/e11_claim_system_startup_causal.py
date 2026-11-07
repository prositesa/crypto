import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
BASE = 'b9cfb0daf71cbaf79aa003b784ef7d8c08eef429'
TEST = 'tests/unit/service/test_system_startup_recovery.py'
GH = 'C:/Program Files/GitHub CLI/gh.exe'

def run(argv: list[str], *, tree: Path = W) -> bytes:
    return subprocess.check_output(argv, cwd=tree)

def git(*args: str) -> bytes:
    return run(['git', *args])

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert not git('status', '--porcelain')
assert not (W / TEST).exists()
Q.mkdir(parents=True, exist_ok=True)
proof = Q / 'TEST_ONLY_CLAIM_AND_OWNERSHIP.json'
assert not proof.exists()
prs = json.loads(run([GH, 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open', '--limit', '100', '--json', 'number,headRefName,headRefOid']))
assert len(prs) < 100

def files(pr: dict[str, object]) -> dict[str, object]:
    raw = run([GH, 'api', f'repos/prositesa/crypto/pulls/{pr["number"]}/files?per_page=100', '--paginate', '--jq', '.[].filename'])
    paths = raw.decode('utf-8').splitlines()
    assert paths
    return {**pr, 'count': len(paths), 'claims_new_test': TEST in paths, 'file_list_sha256': hashlib.sha256(raw).hexdigest()}

with ThreadPoolExecutor(max_workers=4) as pool:
    checked = list(pool.map(files, prs))
assert not any(p['claims_new_test'] for p in checked)
state = ('e11_takeover / Root coordinator / win-naji; TEST-ONLY original SYSTEM recovery causal preparation CLAIMED before authoring. SAME project canonical cache/memory, isolated bounded branch codex/p5-system-startup-recovery based frozenqueryb9; oldqueryb9 and PAPERf1 remain frozen. Lease ONLY NEW whole tests/unit/service/test_system_startup_recovery.py +own HANDOFF. Actual SystemClock/original native Store/Writer/financial/AsyncOmsRuntime registered actors, original native SystemLedger and20000 historical dispatch rows plus CREATED/SENT/foreign scope;2s watchdog is subjectonly, shared functional waits unchanged. Engine/OMS/runtime_inputs/journal/runtime.py/oldtests/source are READONLY until actual original causal native result and explicit product lease. PLANa370/S3/E11/E13/AM5 preflight8c368e64 +fixtureABI8dcc7d45 apply. All open PR file inventories checked no owner of NEW path. Native0 while ClaudeTRAIN7 exclusive. Next author one actual original causal case, source/static/clean defaultpregate packet; no guessed blocking remedy or fullH5/phase claim.')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
now = '- **P5 SYSTEM startup recovery CURRENT:**'
row = '| P5 SYSTEM startup recovery |'
summary = '- P5 SYSTEM startup recovery:'
assert not any(x.startswith((now, row, summary)) for x in lines)
anchor = '- **ROOT/E11 native QUERY producer CURRENT:**'
hits = [i for i, x in enumerate(lines) if x.startswith(anchor)]
assert len(hits) == 1
lines.insert(hits[0] + 1, now + ' ' + state)
anchor = '| Native QUERY order/fill pending producer |'
hits = [i for i, x in enumerate(lines) if x.startswith(anchor)]
assert len(hits) == 1
lines.insert(hits[0] + 1, row + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |')
anchor = '- إصلاح تعليق فحص المالك محفوظ،'
hits = [i for i, x in enumerate(lines) if x.startswith(anchor)]
assert len(hits) == 1
lines.insert(hits[0] + 1, summary + ' حُجز اختبار سببي حقيقي لاسترجاع أوامر SYSTEM قبل التشغيل. ملفات المنتج محفوظة دون تعديل حتى قياس السبب؛ التشغيل الفعلي محجوز لكلاودي حاليًا، وإغلاق ٥ و٦ ما زال مفتوحًا.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
record = {'utc': datetime.now(timezone.utc).isoformat(), 'base': BASE, 'branch': 'codex/p5-system-startup-recovery', 'tree': str(W), 'lease': [TEST, 'docs/HANDOFF.md'], 'product_write_lease': False, 'all_open_pr_inventory': checked, 'native': 'UNRUN /0 while TRAIN7 exclusive', 'plan': 'a370/S3/E11/E13/AM5; preflight8c368e64/fixture8dcc7d45', 'canonical_cache_memory': str(R)}
proof.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim original native SYSTEM recovery causal control before authoring'], ['git', 'push', '-u', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
(Q / 'TEST_ONLY_CLAIM_COMMIT.json').write_text(json.dumps({'head': head, 'claim_sha256': hashlib.sha256(proof.read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print('CLAIM', head, 'PRS', len(checked))
print('PROOF', hashlib.sha256(proof.read_bytes()).hexdigest())
