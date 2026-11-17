from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'user-phase56-first-stop-later-20261117'
DECISION = 'PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117'


def git(*args, data=None, env=None):
    return subprocess.run(['git', '-C', str(R), *args], input=data, env=env,
                          capture_output=True, check=True).stdout


def out(*args, **kwargs):
    return git(*args, **kwargs).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert out('symbolic-ref', '--short', 'HEAD') == 'main'
old = out('rev-parse', 'HEAD')
assert out('ls-remote', 'origin', 'refs/heads/main').split()[0] == old
names = ['docs/spec/readme-answers.md', 'docs/HANDOFF.md']
before = {name: (R / name).read_bytes() for name in names}
for name, raw in before.items():
    assert git('show', old + ':' + name) == raw, name
    expected_oid = out('rev-parse', old + ':' + name)
    assert out('ls-files', '--stage', '--', name).split()[:3] == ['100644', expected_oid, '0']
assert all(DECISION.encode() not in raw for raw in before.values())
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
heading = b'## 2026-11-17 - Stop phases 7 through 20 until phases 5 and 6 close'
readme = before[names[0]]
assert readme.count(heading) == 1
start = readme.index(heading)
end = readme.find(b'\n## ', start + len(heading))
if end < 0:
    end = len(readme)
section = '''## 2026-11-17 - Stop phases 7 through 20 until phases 5 and 6 close

Decision PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117. The user explicitly ordered:

1. «وقّف شغل المراحل7إلى20، واحفظحالتهافيHANDOFF، وكمّلهابعدإغلاق5و6».
2. «الطريقالكاملللمرحلة5أولويةأولىولهأولدورعلىالراوتر».
3. «المرحلة6تكملوالأولويةللييخدمالطريقالكامل».
4. «ادمجتفعيلالحاوياتالثلاثفورًا لأنهيسرعالاثنين».

This supersedes all earlier Phase7-20 continuation and parallel-development permissions while Phases5/6 remain open. Stop their source work, tests, builds, provider actions and helpers now; only preserving existing state, HANDOFF, commits and sync is permitted. Preserve every branch, pending patch, artifact and failure. Resume those same saved phases after full closure of5/6 under the existing ordered-continuation instruction; no new routine handover question is required. Explicit provider opt-ins, sign-in and LIVE restrictions remain unchanged.

The full protected Phase5 path (startup, one PAPER order, durable save, restart, correct recovery) has first priority and the first available qualified native router run. Phase6 continues with priority for its actual prerequisites and producers supporting that path. A Phase6 component run must not take the first native turn from a ready full-path Phase5 run. Root-P5 coordinates the priority queue; Root-P6 supports it.

Give the standalone test-container target selector immediate review/integration/merge priority so all three existing test containers can serve5/6. Resolve its actual dependencies and required source review, checks and verified ordinary merge without another user approval question; this instruction does not label unfinished checks GREEN or permit tests in the product container. Use the official native router runner, preserve existing runs/locks, and record actual target/capacity qualifications. RouterOS operations remain the user's act.

Existing Full203 continues unless it conflicts with Phase5's hardware queue. Work that is genuinely required by5/6, such as the already claimed private pre-gate history fix and the test-target selector, belongs explicitly to the5/6 team; it is not permission to keep a later-phase chat or helper doing phase work. Stop messages alone are not proof of idle: record the owners' actual saved handoffs and helper termination acknowledgments. The user's further observation was «اشوفمحادثات7و8و9شغالهلسه».

'''.encode('utf-8')
after_readme = readme[:start] + section + readme[end:]
ls = before[names[1]].decode('utf-8').splitlines()
line = (f'ANSWER {stamp} TO ALL ASSISTANTS / CLAUDE / ROOT: USER_PHASE56_FIRST_STOP7_20 CURRENT '
        f'{DECISION}. ImmediateUSERPAUSE all7-20 source/tests/builds/helpers; saveHANDOFF/commit/sync only, preserveallwork, resumeSAMEsavedphases afterfull5/6closure withoutnewroutinehandover. '
        'FULLP5 protectedstartup-onePAPER-save-restart-recovery firstpriority/firstreadyrouterturn; P6priorityonlyactualsupportingprerequisites/producers. '
        'Standalone3-test-containerselector hasIMMEDIATEreview/integration/verifiedmergepriority, resolveactualdependencies/requiredgates ratherthanwaive. '
        'Full203continues unlessconflictingP5hardwarequeue. Existing5bfix+selector areexplicit5/6ownership, no laterphasecontinuationloophole. '
        'Root-P5alreadySENTactualstoptoP7 01a1e726-55ac-7c22-bd32-7faceb0fc747/P8 01a1e732-45cb-7dc2-84a7-76f8cfd1291b/P9 01a1e7b4-b685-7df2-8a07-5d45b95f1e98; '
        'actualidle/helperstop/HANDOFFack verification remainswithRoot-P5, notinferredfromsend. Claude muststophis7-20lanesandhandoffselectorcurrentPR/source/checks toRootnow. '
        'NoSource13expansion/UI/newlaterwork/DockerP8/native6aheadreadyfull5. Both5/6OPEN; gates/review/sourceidentity/verifiedmerge/deploy/LI VEboundariesheld.')
line = line.replace('LI VE', 'LIVE')
assert not any('USER_PHASE56_FIRST_STOP7_20 CURRENT' in item for item in ls)
at = ls.index('## Now (current entries only)') + 1
ls[at:at] = ['', line, '']
for prefix in ('- المرحلة٧:', '- المرحلة٨:'):
    ids = [i for i, item in enumerate(ls) if item.startswith(prefix)]
    assert len(ids) <= 1
    if ids:
        ls[ids[0]] = prefix + ' موقوفة بأمر المستخدم حتى إغلاق٥و٦؛ الحالة المحفوظة: ' + ls[ids[0]][len(prefix):].lstrip()
queue = [i for i, item in enumerate(ls) if 'ROOT priority merge queue CURRENT' in item]
assert len(queue) == 1
ls[queue[0]] = ('- **ROOT priority merge queue CURRENT (2026-11-17):** Userdecision ' + DECISION + ': standalone test-target selector for all3 existing test containers hasIMMEDIATEreview/integration/verifiedmergepriority, includingactual safe-public203 prerequisite/sourcechecks; do notwaitforlaterphasework oranotheruserapproval. Completeactualrequiredgates/sourceIR/dependencies/expectedheadandordinaryverifiedmerge, neverunfinishedautoMerge. Next remainingfoundation173/HTTP188/PRIMARY181 work servesFIRSTFULLP5 protectedPAPERpath; P6actualsupportingproducers follow. Root-P5 ownsfinalqueue/merge; Root-P6 fixesprivate5bhistory/current203qualification. Full203currentlyrunning staysunlessP5hardwareconflict. NativefirstreadyFULLP5, thenqualifiedsupport; all7-20source/build/test/helperactivityPAUSED_BY_USER/saveonly. CurrentPRheads/resultsremainintheirindividualrows, no statusinferredfromthisqueue.')
row = '| User priority: full5/6 and later phases stopped | Root-P5 coordinator /Root-P6 support /all assistants | EFFECTIVE NOW ' + DECISION + '. Later7-20 save-only; actualstopacks verified byP5. FirstreadyfullP5 nativepath, P6supportingproducers; 3-test-targetselector immediatequalifiedmergepriority. Full203kept; no userroutinehandover/gatewaiver. |'
assert not any(item.startswith('| User priority: full5/6 and later phases stopped ') for item in ls)
at = next(i for i, item in enumerate(ls) if item.startswith('| Phase 6 full closure '))
ls.insert(at + 1, row)
summary = '- أُوقفت أعمال٧إلى٢٠ بأمر المستخدم مع حفظها؛ المسار الكامل في٥ له الأولوية وأول دور على الراوتر. تستمر٦ بما يخدمه، ودمج دعم حاويات الاختبار الثلاث أولوية فورية مع استيفاء شروطه. التحقق من توقف الفرق فعليًا جارٍ؛ لا إغلاق معلن لـ٥أو٦.'
at = ls.index('## ملخص للمستخدم (Arabic summary for the user)') + 1
ls[at:at] = ['', summary, '']
after = {names[0]: after_readme, names[1]: ('\n'.join(ls) + '\n').encode('utf-8')}
for name, raw in before.items():
    (E / (Path(name).name + '.before')).write_bytes(raw)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_INDEX_FILE=str(E / 'metadata.index'))
git('read-tree', old, env=env)
oids = {}
for name, raw in after.items():
    oid = git('hash-object', '-w', '--stdin', data=raw).decode().strip()
    oids[name] = oid
    git('update-index', '--cacheinfo', '100644,' + oid + ',' + name, env=env)
tree = out('write-tree', env=env)
assert set(out('diff-tree', '--no-commit-id', '--no-renames', '--name-only', '-r', old, tree).splitlines()) == set(names)
head = git('commit-tree', tree, '-p', old, data=b'Record user priority for full Phase5/6 and stop later phases\n').decode().strip()
(E / 'CANDIDATE.json').write_text(json.dumps({'parent': old, 'head': head, 'tree': tree}, indent=2) + '\n', encoding='utf-8')
assert out('rev-parse', 'HEAD') == old
assert all((R / name).read_bytes() == raw for name, raw in before.items())
git('update-ref', 'refs/heads/main', head, old)
for name, raw in after.items():
    assert (R / name).read_bytes() == before[name]
    temp = E / (Path(name).name + '.install.tmp')
    temp.write_bytes(raw)
    os.replace(temp, R / name)
    git('update-index', '--cacheinfo', '100644,' + oids[name] + ',' + name)
git('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/main')
assert out('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
result = {'at': stamp, 'status': 'USER_DECISION_UPDATED_ONCE_MAIN_COMMITTED_REMOTE_VERIFIED',
          'decision': DECISION, 'parent': old, 'head': head, 'tree': tree,
          'changed_paths': names, 'protected_content_IO': False,
          'stop_message_is_not_idle_proof': True, 'phase5': 'OPEN', 'phase6': 'OPEN',
          'readme_sha256': sha(after_readme), 'handoff_sha256': sha(after[names[1]])}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
