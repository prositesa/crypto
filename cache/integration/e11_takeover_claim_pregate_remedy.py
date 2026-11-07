import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
BASE = '446177ae69796e3fcc80316648ebcf0e7511b464'
PATHS = ('tests/unit/deploy/test_brain_clock_daemon_relay.py', 'tests/unit/deploy/test_brain_status_cancel_native.py', 'tests/unit/store/test_account_seed.py')

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert not git('status', '--porcelain').strip()
assert not Q.exists()
Q.mkdir()
prs = json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open', '--limit', '100', '--json', 'number,headRefName,headRefOid,files'], cwd=R).decode('utf-8'))
assert len(prs) < 100, 'Open PR inventory requires pagination before ownership claim'
owners = [{'number': pr['number'], 'branch': pr['headRefName'], 'head': pr['headRefOid'], 'leased_files': [f['path'] for f in pr['files'] if f['path'] in PATHS]} for pr in prs if any(f['path'] in PATHS for f in pr['files'])]
(Q / 'OPEN_PR_OWNERSHIP.json').write_text(json.dumps({'utc': datetime.now(timezone.utc).isoformat(), 'complete_open_prs': prs, 'leased_file_owners': owners}, indent=2) + '\n', encoding='utf-8')
cause = Q.parent / 'ORIGINAL_SOURCE_PREGATE_RED.json'
assert cause.exists()
functions = ast.parse((W / 'src/trader/store/repos/execution.py').read_text(encoding='utf-8'))
callee = next(n for n in functions.body if isinstance(n, ast.FunctionDef) and n.name == '_ownership_history')
assert [a.arg for a in callee.args.args] == ['writer', 'book', 'clock', 'orders', 'order_sequences', 'positions']
assert not (W / 'tests/unit/service/test_account_seed.py').exists()
claim = {'state': 'ROOT_RELEASED_MEASURED_STATIC_REMEDY_CLAIM_BEFORE_EDITS', 'base_head': BASE, 'owner': 'e11_takeover / Root01a187fc / win-naji', 'paths': PATHS, 'original_sha256': {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in PATHS}, 'cause': {'path': str(cause), 'sha256': hashlib.sha256(cause.read_bytes()).hexdigest(), 'measured': 'Original mandatory pregate exact missing positions argument plus six exact source-hash pin mismatches. No native measured getter cause.'}, 'root_scope': 'Supplemental exact3 tests released by Root; actual Store path corrected explicitly before edits. Own same query branch only. Pins are source tables: notice/claim here before change, no shared format or product edit.', 'repair': 'Only six literal _PINS values in two deploy tests, plus PositionRow import/original _cold_ownership_scan fixture using original actual _ownership_rows materialized PositionRow source as required sixth argument. No seed JSON -> PositionRow conversion/default or test assertion/budget/product changes.', 'holds': 'All original c0fa product source, original causal SystemClock20k/heldWriter test UNRUN unchanged; no hot getter fix before allowed causal measurement, no native/full dispatch; pregate clean+printed affected receipt before train acceptance.'}
(Q / 'CLAIM_BEFORE_EDITS.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
original = p.read_bytes()
lines = original.decode('utf-8').splitlines()
state = ('e11_takeover SAMEtask; supplemental claim BEFORE edits from clean446177. Root RELEASED ONLY tests/unit/deploy/test_brain_clock_daemon_relay.py +test_brain_status_cancel_native.py six literal source pins, and actual tests/unit/store/test_account_seed.py fixture _cold_ownership_scan required sixth positions input (service/ path was wrong/nonexistent, no file invented). Measured original7 pregateRED8335 retained; exact actual callee sixargs and script hashes establish cause. Reuse original _ownership_rows materialized PositionRow query inside existing fixture transaction, no fabricated/default positions or seed-JSON projection. OpenPR affected ownership inventoried, Root release/no other writer; shared pin-table notice is this claim. No product/hot-getter edit/native before original causal, productc0fa/testaf52 held. Next exact3 source repair ->clean commit ->DEFAULT currentmain pregate ->printed all-owner affected scope; no native/full until Root turn. Evidence hot-owner-causal-v1/pregate-remedy-v1/CLAIM_BEFORE_EDITS.json. Original QUERY/ABSENT/PAPER/full5/6OPEN.')
for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
prefix = '- ضابط E11 السببي محفوظ وكود المنتج لم يتغير؛'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- سُلّمت لكوديكس ثلاثة ملفات اختبار محددة لإصلاح فحص التجهيز المثبت: ست بصمات قديمة واستدعاء ناقص. سيقرأ الاختبار المراكز الفعلية من مصدرها الأصلي؛ كود المنتج واختبار سبب تعليق الكاتب لم يتغيرا ولم يبدأ تشغيل فعلي.'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines.insert(lines.index('## Now') + 2, 'ANSWER ' + stamp + ' TO ROOT/CLAUDE: CLAIM BEFORE exact3-test pregate repair under Root release; original7 RED preserved, actual Store fixture path corrected, pins/shared-table notice before edits. No native/full/getter remedy before original causal measurement.')
assert p.read_bytes() == original
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim measured E11 pregate fixture repairs before edits'], ['git', 'push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(args, cwd=W, check=True)
print('CLAIM', git('rev-parse', 'HEAD').decode().strip())
print('OPEN_PR_OVERLAP', json.dumps(owners))
