from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
D = Path('\\\\?\\' + str(D))
N = D / 'partial-first-mount-20261112/continuation-v1/stopped-v2'
raw = (N / '03-stopped-containers.rsc').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '81761954422007ca75a6242145671619fef35723d1344c6c55c7fb05eb86a175'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
review = N / 'ROOT_RELEASE.json'
assert not review.exists()
review.write_text(json.dumps({'time': stamp, 'status': 'RELEASED_USER_FOUR_STOPPED_CONTAINER_ADDS_ONLY', 'operator_sha256': hashlib.sha256(raw).hexdigest(), 'independent_review': {'reviewer': '/root/anyio_maintenance', 'verdict': 'CLOSED0_SOURCE_ONLY', 'exact_delta': 'Actual41 witness bound; three regex original-escaping repair; reserved env rename and first declaration/subsequent assignment. All four original add lines exact. No residual change.'}, 'actual41_witness_sha256': '398dc041fcd84fd990ed59075eac0289241c3d877d06bf17e7f6d342d4febb95', 'before_effect': 'Rechecks complete41 IDs/tuples, original4 container identity/config,4veth and5 publicfixture env identities/config,isolation,prepared layout and exactimage size. Refusal before adds on drift.', 'remaining': 'User operator result pending. No import/mount replay, no removal, no starts. Actual stopped identities/target image healthcheck and Q7 disposition required before every role/probe start.'}, indent=2) + '\n', encoding='utf-8')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, text=True, encoding='utf-8').strip()
paths = [R / 'AGENTS.md', R / 'docs/spec/mistakes-ledger.md', R / 'docs/HANDOFF.md']
for p in paths:
    assert not git('status', '--porcelain', '--', str(p.relative_to(R)))
old = {p: p.read_text(encoding='utf-8') for p in paths}
rule = '- RouterOS continuation rendering preserves the original quoted regex escaping as literal bytes, checked automatically against the source before release. Do not name local variables after built-in properties (for example env); use task-specific names and one declaration followed by assignments. Preserve rejected drafts; a source-review defect is not evidence of the cause of a separate operator error.\n\n'
assert rule not in old[paths[0]]
rules = old[paths[0]].replace('## 5. Before you stop', rule + '## 5. Before you stop', 1)
ledger = old[paths[1]] + '''
### 2026-11-12 Root / continuation reviewer: RouterOS regex bytes and reserved local property names

Before releasing the four stopped-container continuation, independent source review found that its draft encoded three subnet regexes with one literal backslash instead of the original two within RouterOS quoted strings. It also used local env, which is a built-in container property name reserved by the documented variable contract. Neither draft was executed. The new bound operator preserves original regex bytes and uses si9bEnvId/si9bVethId with one declaration followed by assignments; no claim is made that repeated local declarations alone were proven invalid.

The actual user41 ID/tuple witness is 398dc041; source-derived tuple equality, complete-text inverse for the narrow changes and exact original four add lines are automated in bind_si9b_stopped4_20261112.py and the v2 BOUND_PROOF.json. Original draft ef4c3d40 and unexecuted v1 d7b9f5c2 are preserved. Independent exact v2 review CLOSED0_SOURCE_ONLY on81761954. There is no container start, mount/env/veth change or cleanup in that operator. This does not explain the earlier duplicate mount error: its execution timing/cause remains unknown, and the later complete41 actual inventory is the current state. User output, actual stopped states and target healthcheck disposition remain required.
'''
handoff = old[paths[2]]
note = f'''
ANSWER {stamp} TO CLAUDE/ROOT: Actualuser full41 mount tuples and IDs COMPLETE/MATCH original64-104, witness398dc041 (first*F through*37 exactmapping). Earlier duplicate si9b-ws /data/si-out error preserved; timing/causeUNKNOWN, no further mount/import replay. Bound fourSTOPPED add operator81761954 in D/partial-first-mount-20261112/continuation-v1/stopped-v2 now independentreview CLOSED0_SOURCE_ONLY. Three draftregex escapes and reservedlocalenv corrected BEFORE any execution, originaldraft/v1 retained; samefix byte/inverse guards+AGENTS/ledger recorded. Root RELEASES ONLY exactfouroriginal105-108 adds, all fresh before-effect identity/config/isolation/layout/image checks. UserresultPENDING; no start/removal/HCwaiver. Actualtargethealthcheck HOLD remains beforeANYstart.

ANSWER {stamp} TO CLAUDE/ROOT: CandleKeeper currentee476 FIRST5 newlocal controls TERMINAL5PASS/0other/0deselected/CLEAN/sourceheld, ROOT_ACTUAL_RESULT2c40c5fd, pytest2.85s/gatestep11.4s. CurrentDEFAULTPG0/207 and sourceIR reused; no readiness-cure/native/full207 or phase acceptance. AnyIO R3 actualoriginal fullresolution nowrunning session50980 after failedDEV diagnostic57/all56held hash join974dcba9; no dependency adoption yet. Startup observer cbdf claim and nonflat471 source remain in their current disjoint scopes; protection/Claude actualPRIMARY integration stillWIP. Full5/6OPEN.

'''
i = handoff.index('\n', handoff.index('## Now')) + 1
handoff = handoff[:i] + note + handoff[i:]
summary_old = '- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر. اكتمل النقل والتجهيز وفحص الاستمرارية ونسخ الصورة بحجمها الدقيق. أول ربط مجلد تحقق فعليًا؛ وبعد انقطاع الاتصال أكد الجرد أنه الوحيد، فأرسلنا كتلة البقية المحروسة. نتيجتها والحاويات الموقوفة وفحص صحتها وتشغيل الأدوار والنشر والقبول ما زالت باقية.'
summary_new = '- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر. اكتمل النقل والتجهيز وفحص الاستمرارية ونسخ الصورة، والروابط الـ٤١ ومعرّفاتها مطابقة فعليًا. أمر إنشاء الحاويات الأربع الموقوفة جاهز بعد المراجعة؛ نتيجته وفحص الصحة وتشغيل الأدوار والنشر والقبول ما زالت باقية.'
assert summary_old in handoff
handoff = handoff.replace(summary_old, summary_new, 1)
for p, value in zip(paths, (rules, ledger, handoff), strict=True):
    assert p.read_text(encoding='utf-8') == old[p]
    p.write_text(value, encoding='utf-8')
git('add', 'AGENTS.md', 'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: bind actual mounts and release reviewed stopped-container continuation')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD'))
