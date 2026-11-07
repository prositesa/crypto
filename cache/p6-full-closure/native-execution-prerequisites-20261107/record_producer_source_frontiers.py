from pathlib import Path
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
path = ROOT / 'docs/HANDOFF.md'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT) == b''
prior = path.read_bytes()
text = prior.decode('utf-8')

def update(title, task, owner, body):
    global text
    pattern = r'^- \*\*' + re.escape(title) + r' CURRENT:\*\* .*$'
    text, n = re.subn(pattern, '- **' + title + ' CURRENT:** ' + body, text, flags=re.M)
    assert n == 1, (title, n)
    rows = text.splitlines()
    ids = [i for i, line in enumerate(rows) if line.startswith('| ' + task + ' |')]
    assert len(ids) == 1, task
    rows[ids[0]] = '| ' + task + ' | ' + owner + ' | ' + body + ' |'
    text = '\n'.join(rows) + '\n'

update('P5 closed native gate-write profile', 'P5 closed native gate-write profile', 'Root source / UID review / win-naji',
       'Actual producer source374ffc544 is pushed; whole old module AST is exact outside new closed DATA view +one key import. Existing policy/read purposes/client/software/IMAGE are byte-exact; no new opener/pool/approval. '
       'UID nonauthor whole2 review03018b88 CLOSED0. FIRST new18 frozen Linux B retained RED16PASS2FAIL, rawb0fac2fa3706c2a6622a27b2b75a03f5c8d6579e6f32535d3135658328434c49, full2476/ZIPbab59c9c/allguardsheld/ownCID0. '
       'Both settings-identity fixture cases attempted mkdir twice before product. Source f8904f28cda50c29b2f9fbb230594ba1caeb8f27 changes ONLY two calls to dataclasses.replace of verified original frozen Settings plusimport; same Bootstrap/maps/versions, inverse whole text/allassertions/product exact. '
       'ONLY failed2 literal[settings] now preparing/running; original16 not replayed. Separate closed outer preflight validates only these actual literal IDs, common367ed/innerlinux_gate/freeze+run AST unchanged. '
       'Remedy-delta UID review pending, no readiness/whole18 pass claim. SamePR134 integration and actual PassedPhaseSource/default factory/ARM/fullgates/phase acceptance OPEN. Evidence p5-gate-write-profile-20261107/failed2-remedy.')
update('P6 current train6 foundation resolution', 'P6 current train6 foundation resolution', 'E11 author / Root review / win-naji',
       'Actual ordinary merge f629e8086 pushed to SAME PR142, exact delivered train6 carrier9b2e9134d parents retained; all26 conflict stages saved. Actual Root Brain/Safety and delivered read/codec algorithms combined without whole134 app import; original27 Root test nodes exact and only explicit exchange-time fixture port adapts incoming27. '
       'Completed status4 8ab+d1049 port uses Root25oldPASS+failed1repairPASS evidence. Narrow history-time helper is authored before ID/since filters; actual future stored-history composition controls remain UNRUN. '
       'One concurrent freeze sequencing error is preserved as UNQUALIFIED for physical-source qualification; exact old Git commit/archive is evidence only, not a run. Owner requalifies actual inputs/statics/inverse before new source tests. '
       'No full foundation gate released; current TRAIN6C remains priority, Root temporary2 slots total. Actual acceptance/review/currentARM/fullgates/deploy and phases5/6 OPEN. Source claim CURRENT_TRAIN6_FOUNDATION_RESOLUTION_CLAIM.json.')
update('P5 scoped Recon repair ownership', 'P5 scoped Recon repair ownership', 'P6 source / Root review / win-naji',
       'Actual prior source93d controls6 PASS and native original risk/spec/Clock/guard/plan-to-SAME-TX1 bridge remain bounded valid evidence, not replayed. '
       'Current82bbb focused3 retained RED1PASS2FAIL, raw0b29ae0ede4003ca4e34b7e7c6733672be989af847655400a7e94be502a1f6f3/allguardsheld/ownCID0. New all-state guard-job inventory PASSED. '
       'Both source-read controls reached genuine BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF: new census called public bounded snapshot API from Writer callback. Actual source ba91cb96ebc4399258ef93c3dec372dfbc7d9f7f corrects private same-Writer pending reader; original bounded public read/Writer guard/budgets/test assertions unchanged. '
       'Root read actual Store/service delta; failed2-only pending/running, guard1 not replayed. Callback extraction is a function split: no actual current wholeH1-H5 precheck was qualified. Owner acknowledged sequencing debt; unchanged anchor/row hashes are not execution. Actual current H1-H5 remains required before acceptance/merge, after TRAIN6C if needed for load, failures fixed samePR. '
       'Local placeholder remains PENDING until complete actual census, QUERY adoption/two-stable-read/firstfill/cover/replay path qualifies. No runtime/phase acceptance. Evidence recon-adoption-consumer-preflight/local-empty-census-v1/owned-cover-reader-remedy.')
summary = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert text.count(summary) == 1
text = text.replace(summary, summary + '- الربط قيد التحقق: قراءة الصلاحيات منجزة ضمن نطاقها؛ مصدر اتصال الكتابة نجح١٦ وفشل تجهيزان فقط وهما تحت الإصلاح والتحقق. الدمج الحالي للدفعة٦ مع أساس السادسة محفوظ، وفحص الدفعة الكامل جارٍ. المصنّع النهائي والخزنة والنشر والقبول ما زالت مفتوحة.\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: record actual producer results and current integration frontiers'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=ROOT, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/main'], cwd=ROOT, text=True).split()[0] == head
print(head)
