from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
P = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1').resolve()
assert P.is_relative_to(R.resolve())
P = Path('\\\\?\\' + str(P))
label = 'DIAG-PRIMARY-KIND-C703-R2-ARM-A'
run = R / '.claude/worktrees/run-primary-typed-kind-c703-r2-arm/.cache/linux-gate' / label / 'run-0001'
receipts = R / '.cache/integration/receipts'
receipt = json.loads((receipts / (label + '.json')).read_text(encoding='utf-8'))
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == receipt['after']['head'] == 'c703634508100bdc561b731f61eb8008d4e42030'
assert summary['complete'] and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes'] == {'failed': 1}
raw = (run / 'router-pytest-A.log').read_bytes()
text = raw.decode('utf-8')
assert 'PAPER_FUNDING_CUT_NO_LONGER_CURRENT' in text and '"clause":"CLOCK_SNAPSHOT"' in text
assert 'typed_kind_cost=' not in text
for name, suffix in [('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json'), ('router-result.json', '.native-result.json'), ('failures.json', '.failures.json'), ('observed-results.json', '.observed-results.json')]:
    value = (run / name).read_bytes()
    dst = receipts / (label + suffix)
    if dst.exists():
        assert dst.read_bytes() == value
    else:
        dst.write_bytes(value)
result = {'grade': 'ACTUAL_NATIVE_INITIAL_SETUP_FAILED_BEFORE_KIND_COLLECTOR', 'head': receipt['before']['head'], 'pytest_seconds': 47.37, 'stage_seconds': summary['steps']['pytest-A']['seconds'], 'outcomes': {'failed': 1}, 'source_identity': receipt['identity'], 'run_removed': True, 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'measured_boundary': 'Original funding.validate original CLOCK_SNAPSHOT clause at line518; no type-kind measurement. R1 initial funding-history TIMEOUT retained separately. No clock-guard relaxation authorized.', 'next': 'No unchanged retries. Root strict issued-cut/current-root pairing repair and earlier setup diagnosis; original ClockSnapshot equality remains mandatory. No accepted P4/order/result/default/phase.'}
(P / 'ROOT_NATIVE_R2_UNREACHED_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')

proposal = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1'
proposal = Path('\\\\?\\' + str(proposal.resolve()))
for name, expected in [('SERVICE_SEALED_FUNDING_CUT_PROPOSAL.json', 'd5a8277fdd92a0f38150bcce28f551c2964a3c6a064a0824cf45c9eb9a2dab3d'), ('SERVICE_SEALED_CUT_HISTORY_ADDENDUM.json', '6929aa433930916214e2ae523d16f49db5d3671a8c49def2915b9186d3922436')]:
    assert hashlib.sha256((proposal / name).read_bytes()).hexdigest() == expected

hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'''ANSWER {stamp} TO CLAUDE: FULL21:45 RouteBv2/Q1-Q15 and21:58 IMAGEBUILT record READ. v2 3c437230 and IMAGE_BUILD_RECORD5ea58fd7 assigned independent full design/image-input review; Root disposition follows actual findings. Image build is STATIC ONLY, no source-image/native/kit/transport/router acceptance inferred; no kit to user/router act before reviewed concrete result. Existing actualRouteA8e96 GREEN/CLEAN reused without replay. Current claimed S2/S3 and RouteB remain yours until STOP98 ONEwrapup; Root will inherit all unfinished work then.\n
ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} terminal47.37s pytest/50.8s stage RED1/CLEAN/removed/sourcec703 unchanged. Before collector/controlledmanualchain, original Funding.validate fails CLOCK_SNAPSHOT clause518, distinct from R1 historyTIMEOUT and E11 negative-age failure. Fullraw/summary/native-result/failures/observed/receipt saved; ROOT_NATIVE_R2_UNREACHED_RESULT.json. NO type-kind data or performance inference; no further unchanged retry. Root CLAIM BEFORE SOURCE win-naji/Codex01a187fc codex/p5-funding-cut-currentness from exactdae78d57207b5393c4c399166fd5562acdd37f2d under existing PR162/finaltrain dependency. Lease ONLY paper_funding.py issued private funding-material/provenance capture and validate pairing + whole NEW test_paper_funding_cut_currentness.py, AGENTS/ledger/HANDOFF corresponding finding. E11 strict proposal d5a8277f +history6929 READ. Keep cut0 same object/body/UTC/MONO/financial Source enrollment; NOW original12conditions, original4s horizon+ClockSnapshot equality+source closure+record/native connection name/generation retained. Replace only mixed Root1/point0 comparison by exact sealed material/lineage/originalHistory0+Observation0 identity+original accepted-order provenance. Same-material RESTrefresh-aftercut/copy/substitution/tamper MUSTREFUSE; genuine later same-generation/material mark may advance currentRoot with originalcut unchanged. No financialmath/_forecast guard relaxation/price/ENTRY/clock budget/Source.enroll change, no product function move/split/rename. New genuine continuous-mark positive+negative controls before failed Service positive retry. UID app/bootstrap and E11 Service9 scopes disjoint, MARKETHOOK17UNRUN, final wholetrain/gates/review/merge/deploy/full5/6 OPEN.\n'''
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('exactkind/callerprobe c703 SourceReview+HOST9CLEAN, actualnative.3 RUNNING/no performancecause inferred.', 'exactkind/callerprobe c703 SourceReview+HOST9CLEAN; nativeR1/R2 both pretargetRED/CLEAN, no kinddata/performancecause. Root strictfundingcut/currentRoot repair CLAIMED.', 1)
old = 'وبقي قياس سبب اقتران التمويل في الحالة الأساسية.'
if old in s:
    s = s.replace(old, 'وتبيّن خطأ مقارنة بيانات التمويل الجديدة بوقت اللقطة القديمة؛ تصحيحه جارٍ مع إبقاء قيود الساعة والصلاحية.', 1)
row = '| P5 funding issued-cut/current-root pairing (PR162/final train) | Codex 01a187fc ROOT / win-naji | CLAIMED source pending; exactdae78, d5a8277f+6929 strict history contract | Seal original cut material/provenance; real continuous-mark positive + stale/Clock/lineage/history substitution negatives; no relaxed guard |\n'
board = s.find('| Task |')
if board == -1:
    board = s.find('## Work board')
assert board != -1
# Keep the claim at the existing board; table header names vary across sessions.
line_end = s.find('\n', board)
if s[board:line_end].startswith('|'):
    separator_end = s.find('\n', line_end + 1)
    s = s[:separator_end + 1] + row + s[separator_end + 1:]
else:
    s = s[:line_end + 1] + '\nClaim: ' + row + s[line_end + 1:]
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve native setup failure and claim strict funding cut repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
print('NATIVE_R2_PRESERVED_NO_RETRY; ROUTEB_INBOX_READ; FUNDING_CLAIM_PUBLISHED')
