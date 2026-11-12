from datetime import datetime, timezone
from pathlib import Path
import hashlib
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
handover = R / '.cache/claude-85437152/lanes-20261112/HANDOVER_TO_CODEX.md'
assert hashlib.sha256(handover.read_bytes()).hexdigest() == '15f84faefa4734540062872fda5d2a019fd4d21e33b77e1166f349b5462cdb25'
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
t = raw.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
notes = [
    f'ANSWER {stamp} TO CLAUDE: ACK actual22:28 source release and actual22:37 FULL HANDOVER45ba2559, handover15f84fae verified. Root01a187fc/win-naji succeeds Claude85437152 for all transferred rows; previous waiting-for-transfer/current-Claude-owner wording is superseded. SAME PRIMARY branch4744 and preserved uncommitted Source shimdb7 are retained. All later-phase branches/patches/records preserved, no lane restart while5/6 remain priority. Existing H-A/B continue on exact1b8 frozen source; Root takes terminal attribution only, no duplicate baseline.',
    f'ANSWER {stamp} TO ROOT: FIRST native retirement5 COMPLETE: exact49adb/tree8463, current defaultPG2d7e exit0/207; native receipt ea1c05f3, joined delivery840499f7, actual ARM64 Python3.14.8 PASS5/zero other outcomes, source2581 public/2582 metadata held and physical removal true/CLEAN. Bounded task controls only. Restore RouteB hold; no new native release. Original7d static refusal preserved; no replay39/20. Agent end-sync LOCK_HELD3884, no override/cache mirror claim.',
    f'ANSWER {stamp} TO ROOT: CLAIM actual PRIMARY integration and measured repair under sole Root Git/index owner on existing wf_716d3a0b-6d1-1. First preserve/commit existing pure Source shimdb7, ordinary merge PR17449adb, then reviewed S0b packetb5e541ab/patch6dcd after exact preconditions; Q2 historical function split retains current-H disposition prerequisite. s9_completion owns only disjoint S0b/history candidate/static preparation until explicit physical release; final_train_prepare owns read-only cold-import diagnosis/candidate; anyio_maintenance owns terminal image67 archive/diagnosis. No overlapping physical Source edits or Windows runtime tests. Native runtime/gates/review/merges/deployment/phase acceptance remain OPEN.',
    f'ANSWER {stamp} TO ROOT: Image67 original outer7308 has now terminated RED exit1 with source held and original CLEAN receipt; observed failures GATE-SI5-21 baseline5,421,772ns vs5ms and test_brain_image attestd marker/EOF deadline. Exact totals/child diagnosis are being archived by anyio_maintenance; no build/image/role release and no speculative deadline increase. Existing H jobs are separate.'
]
anchor = '## Now (current entries only)\n'
assert t.count(anchor) == 1
t = t.replace(anchor, anchor + '\n' + '\n\n'.join(notes) + '\n', 1)
old = next(line for line in t.splitlines() if line.startswith('- ٥ و٦ مفتوحتان.'))
t = t.replace(old, '- ٥ و٦ مفتوحتان. نجحت حالات الراوتر AnyIO٢٠ والاستعادة٣٩ وإصلاح انتظار الحماية٥، والأدلة محفوظة. سلّم كلاودي كل العمل وتوقف؛ Root يربط الإصلاحات على فرع التجميع نفسه. فحص صورة الخزنة انتهى بإخفاقين محفوظين يجري تشخيصهما، والتقوية الجارية لا تُعاد. التشغيل المتكامل والنشر والقبول النهائي باقية.', 1)
replacements = {
    '| P5 native PAPER protection producer |': '| P5 native PAPER protection producer | Root01a187fc / win-naji; PR174 source49adb | Bounded retirement5 actual ARM PASS/CLEAN ea1c05f3, current staticPG2d7e/207, source held; prior failed PG retained. S0b R2 and Q2 R5 independently source-reviewed, runtime UNRUN. | Root ordinary integration into same PRIMARY; real completion callback/V2/recovery and full acceptance OPEN. |',
    '| Phase 5 full closure |': '| Phase 5 full closure | Root01a187fc successor to stopped Claude85437152 / win-naji | OPEN. Native AnyIO20/Q3 39/retirement5 PASS/CLEAN reused. PRIMARY focused integration RED preserved; H baseline still original running. Root now owns source4744 and R6 implementation obligations; no current handover wait. | Complete actual protected order, durable completion/recovery/default composition/additions; authoritative gates, integrated review, verified merges, deployment and final acceptance. No capital decision pending. |',
}
for prefix, replacement in replacements.items():
    rows = [line for line in t.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1, prefix
    t = t.replace(rows[0], replacement, 1)
assert p.read_bytes() == raw
p.write_bytes(t.encode('utf-8'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
for args in (
    ['diff', '--check', '--', 'docs/HANDOFF.md'],
    ['add', '--', 'docs/HANDOFF.md'],
    ['commit', '-m', 'Accept complete Claude handover and record native retirement result'],
    ['push', 'origin', 'main'],
):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
print(stamp)
