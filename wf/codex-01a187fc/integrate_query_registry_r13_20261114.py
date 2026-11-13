"""Integrate the reviewed three-file delivery; no runtime or acceptance claim."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
PE = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1'
Q = Path('\\\\?\\' + str(PE / 'DIAG-MODELS-ARCH-65E-A/hyg-current-boundaries-preflight-v1/query-disposition-family-preflight-v1/source-r13-v1'))
C = Path('\\\\?\\' + str(PE / 'clock-publication-remedy-v1'))
N = C / 'query-registry-physical-r13-v1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(root, *args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=root,
                          env=env, check=True, capture_output=True).stdout

assert not N.exists()
assert not git(W, 'status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml').strip()
assert git(W, 'rev-parse', 'HEAD').decode().strip() == '537fa08bb49d4f4ebf15f5e300ad98ec2a4d3e9e'
freeze_raw = (Q / 'SOURCE_FREEZE.json').read_bytes()
assert sha(freeze_raw) == 'ed16d67bb328cdfb72e5d58a3fbe81c6b4df4c401ae14357ea615fb671ec6345'
freeze = json.loads(freeze_raw)
proof_raw = (Q / 'FINAL_PROOF.json').read_bytes()
assert sha(proof_raw) == freeze['final_proof_sha256']
proof = json.loads(proof_raw)
mypy_raw = (Q / 'MYPY5_RESULT.json').read_bytes()
assert sha(mypy_raw) == 'f5326dcd2df28dcc64e3d86584340f68f0b840fa3e079d52642e5e47d860d064'
mypy = json.loads(mypy_raw)
assert mypy['exit'] == 0 and mypy['identity_qualified']
assert proof['independent_source_review']['open_source_findings'] == 0
review = Q / proof['independent_source_review']['path']
assert sha(review.read_bytes()) == 'a7efea82bef873580734da2452bb309b8600a8ce00ad5e6d3e27c472688c472b'
assert proof['independent_source_review']['reviewed_files'] == {name: row['sha256'] for name, row in freeze['files'].items()}
assert mypy['candidate_after'] == proof['independent_source_review']['reviewed_files']
context_mismatches = [name for name, digest in mypy['context_after'].items()
                      if sha((W / name).read_bytes()) != digest]
assert not context_mismatches, context_mismatches
patch = (Q / freeze['patch']).read_bytes()
assert sha(patch) == freeze['patch_sha256'] == 'bfe36c4b9a750e93912f7add40d654cd95ccc90d8ef57d378fa7529849336898'
before = {}
for name, row in freeze['files'].items():
    raw = (W / name).read_bytes()
    assert sha(raw) == row['before_sha256'], name
    candidate = (Q / freeze['immutable_delivery'] / name).read_bytes()
    assert len(candidate) == row['bytes'] and sha(candidate) == row['sha256'], name
    before[name] = raw
for item in proof['configured_static_checks']:
    assert item['exit'] == 0 and sha((Q / item['receipt']).read_bytes()) == item['receipt_sha256']
# The immutable delivered bytes are authoritative. The original delivered patch was
# refused by git apply --check; preserve it unchanged and install the same exact
# reviewed files after full before/after hash and scope checks instead.
N.mkdir()
for name, raw in before.items():
    backup = N / 'before' / name
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes(raw)
for name in freeze['files']:
    (W / name).write_bytes((Q / freeze['immutable_delivery'] / name).read_bytes())
for name, row in freeze['files'].items():
    assert sha((W / name).read_bytes()) == row['sha256'], name
assert set(git(W, 'diff', '--name-only').decode().splitlines()) == set(freeze['files'])
pg_raw = (C / 'current-associated-return-pregate-r13/RESULT.json').read_bytes()
pg = json.loads(pg_raw)
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
now = datetime.now(timezone.utc).isoformat()
state = (
    f'ANSWER {now} TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN, same draftPR181, '
    'RootCodex01a1d35d/win-naji. R13 QUERY strongregistry3 physically integrated '
    'Native94e4/Storee580/lifecyclea93b, freezeed16/patchbfe3; original complete '
    'commit/release/getter bodies share ONE strongdict through THREE pinnedcells; '
    'paired originalCode/globals/defaults/cells/mapidentity before delegation, '
    'builderssealed/PFSfourtuple unchanged/no weakGC/rawmutator/Sourcegrant. '
    'ConfiguredRuff3 and finalMypy5 PASS3/f532/full2085 physicalcontext held, '
    'independent whole3reviewa7ef+guarddelta8ac CLOSED0_SOURCE_ONLY. Prior typing '
    'RED5/5/1 retained; sourcepass is not runtime/HYG/phase acceptance. '
    'Original associatedreturn sourceabcd/tree001d defaultPG TERMINALGREEN0/207/'
    'all2589meta2588RAW4807, recovered via extendedWindows path without rerun. '
    'Original ONEcommit DIAG-E2-RETURN-ONE-R13-A terminal0PASS1FAIL/CLEAN27.1s '
    'on frozenabcd; original returned-data interpretation in progress, no cure. '
    'R12ONE RED1/666a andnegativeRED3/4d9b retained; proof4.23ms/intake3.99s, '
    'no proven Clock/retry/publisher cause. HYGclock actual11PASS874d/EXC73PASS9de2/'
    'cold1PASS40fe/HTTPnative6PASSa852+cleanupd234/nativeprotection5+21 reused. '
    'VEN19 cache source43dc/staticPASS19 has original getter-origin witness OPEN '
    'and MypyHOLD until new stable physicalcontext. RemainingHYG/VEN/PAPERQUERY/'
    'filledprotection/UNKNOWN+nonflatrecovery/default/H1-H5/V/performance/fullgates/'
    'integratedreview/verifiedmerge/release/deploy/acceptance OPEN. '
    'Queue173->188->181 unfinishedDRAFT/noautoMerge. Normal sync13956 '
    'TERMINAL1LOCK_HELD/cache-memorymirrorUNCONFIRMED, no lockbreak. NEXT read '
    'actualassociatedONEreturncause and repair original owner; new currentPG for '
    'registry3, close VENwitness and type context. No LIVE/paid/RouterOS/.2test authority.'
)
rows = {
 'P5 import hygiene current closed boundaries':
 '| P5 import hygiene current closed boundaries | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | SOURCE INTEGRATED R13 Native94e4/Storee580/lifecyclea93b; freezeed16, Ruff3/Mypy5 PASS3/f532/full2085 identity, independent batcha7ef+delta8ac CLOSED0_SOURCE. ONE strongdict in THREE original definingcells, fullmetadata jointlyfenced before delegation; old wholemethod bodies/API/PFSfourtuple unchanged, builderssealed. New1+old4 actualLinux cases UNRUN until genuine approval; currentPG NEXT, fullHYG/phaseOPEN. Clock declaration actual11PASS874d retained. No waiver/weakGC/rawmutator/newSourcegrant. |',
 'P5 current PAPER consumer integration':
 '| P5 current PAPER consumer integration | RootCodex01a1d35d / win-naji; PR181 | OPEN. Sourceabcd current defaultPG GREEN0/207/all2589meta2588RAW4807. Associated ONEcommit DIAG-E2-RETURN-ONE-R13-A TERMINAL0PASS1FAIL/CLEAN27.1s on frozenabcd; actualreturncause interpretation in progress. R12ONE666a RED1/negative4d9b RED3 preserved; proof4.23ms/intake3.99s, three Codeentries do not prove cause. New strongQUERYregistry3 source94e4/e580/a93b integrated/static+independent sourcePASS; next actualcurrentPG. VEN19staticPASS/witness+typingOPEN. HYG11/EXC73/HTTP6/native5+21/cold1 reused; full protectedPAPER/QUERY/protection/recovery/default/performance/gates/review/merge/release/deploy/Phase5 OPEN. |',
}
summary = '- المرحلة٥ مفتوحة: دُمج إصلاح ملكية سجلQUERY بعد نجاح فحوصه الثابتة ومراجعته المستقلة؛ تشغيله الفعلي باقٍ. الحالة الأصلية ما زالت تفشل قبل الموافقة، ويُحلل سببها من بيانات عودة القرار الفعلية. شروط المخاطرة والوقت ثابتة، وبقية متطلبات الإغلاق مستمرة.'
for root in (W, R):
    path = root / 'docs/HANDOFF.md'
    original = path.read_bytes()
    text = original.decode('utf-8')
    lines = text.splitlines()
    matches = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN, same draftPR181, RootCodex01a1d35d/win-naji.' in line]
    assert len(matches) == 1
    lines[matches[0]] = state
    for key, row in rows.items():
        indices = [i for i, line in enumerate(lines) if line.startswith('| '+key+' |')]
        assert len(indices) == 1, (root, key, indices)
        lines[indices[0]] = row
    summary_index = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
    first = next(i for i in range(summary_index+1,len(lines)) if lines[i].startswith('- '))
    lines[first] = summary
    backup = N / ('HANDOFF_W_BEFORE.md' if root == W else 'HANDOFF_MAIN_BEFORE.md')
    backup.write_bytes(original)
    path.write_text('\n'.join(lines)+'\n', encoding='utf-8')
report = W / 'docs/evidence/phase-5/report.md'
old = report.read_text(encoding='utf-8')
start = old.index('Current pre-gate then ONE original commit are NEXT;')
end = old.index('\n\nClock5 Memory', start)
replacement = (
 'Original abcd default pre-gate completed GREEN0/207 with all2589 metadata/2588\n'
 'publicRAW held, result4807a4a3. ONE original commit with associated returns is\n'
 'terminal0PASS1FAIL/CLEAN27.1s on its own frozen abcd snapshot as\n'
 'DIAG-E2-RETURN-ONE-R13-A; returned-data causal interpretation is in progress.\n'
 'No functional cure or whole-phase acceptance is claimed.\n\n'
 'Strong QUERY registry ownership3 is now source-integrated: Native94e4/Storee580/\n'
 'lifecyclea93b, immutable freezeed16/patchbfe3. ONE strong physical-debt dictionary\n'
 'is held by THREE distinct original defining cells; complete original method\n'
 'bodies, actual class/API, PFS FOURtuple and retirement conditions remain.\n'
 'The paired Store fence checks original operations and cell contents before\n'
 'delegation. Builders are sealed; no weak GC, raw mutator or Source grant.\n'
 'Configured Ruff3 and final Mypy5 PASS3/f532/full2085 physical context held;\n'
 'independent integrated source reviewa7ef plus guard delta8ac is CLOSED0.\n'
 'Earlier RED5/5/1 typing results remain historical. New1+old4 actual Linux\n'
 'controls and composed current pre-gate remain pending; no whole-HYG/phase pass.'
)
report.write_text(old[:start]+replacement+old[end:], encoding='utf-8')
record = {'utc':now,'status':'EXACT_REVIEWED_SOURCE3_PHYSICALLY_INTEGRATED_RUNTIME_UNRUN',
 'owner':'RootCodex01a1d35d/win-naji','before_head':'537fa08bb49d4f4ebf15f5e300ad98ec2a4d3e9e',
 'source_freeze_sha256':sha(freeze_raw),'files':freeze['files'],
 'reused_mypy5':{'sha256':sha(mypy_raw),'unchanged_physical_context_files':len(mypy['context_after'])},
 'independent_review_sha256':sha(review.read_bytes()),'original_pregate_sha256':sha(pg_raw),
 'original_return_one':'TERMINAL_0PASS1FAIL_CLEAN27.1S_SEPARATE_FROZEN_ABCD_SNAPSHOT',
 'normal_sync':'13956_TERMINAL1_LOCK_HELD','phase5':'OPEN',
 'preparation_failures':['Unknown prior exec process ids do not establish task outcome; saved result authoritative.',
  'Normal Windows deep-path exists false; extended-path PG result recovered, no rerun.',
  'Read-only metadata display assumed dict for a static list receipt; stopped with AttributeError, no source mutation.']}
record['preparation_failures'].append('Original delivered patch refused by git apply --check before mutation; exact immutable reviewed files copied with full before/after byte identity instead, patch preserved unchanged.')
(N / 'ROOT_PHYSICAL_INTEGRATION.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as out:
    out.write(json.dumps(record,ensure_ascii=False)+'\n')
git(W,'add','--',*freeze['files'],'docs/HANDOFF.md','docs/evidence/phase-5/report.md')
git(W,'commit','-m','Keep native PAPER QUERY debt in original sealed shared cells')
head = git(W,'rev-parse','HEAD').decode().strip()
tree = git(W,'rev-parse','HEAD^{tree}').decode().strip()
print(json.dumps({'head':head,'tree':tree,'evidence':str(N),'integration_sha256':sha((N/'ROOT_PHYSICAL_INTEGRATION.json').read_bytes())}))
