from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env).decode('utf-8').strip()
assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain', '--untracked-files=no', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
evidence = R / '.cache/p6-full-closure/gate-failure-progress-v1/DIAG-GATE-PROGRESS007-ARM-A/ROOT_ACTUAL_RESULT.json'
raw = evidence.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '409e6663966864ec255362a628bf0286f77744ec62518e734d878d6f00e0d9cc'
actual = json.loads(raw)
assert actual['outcomes'] == {'passed': 7} and actual['exit'] == 0
assert actual['router']['removed'] and actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert actual['pack']['files'] == 2488 and actual['deselected'] == 0
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def row(prefix, replacement):
    global s
    matches = [line for line in s.splitlines() if line.startswith(prefix)]
    assert len(matches) == 1, prefix
    s = s.replace(matches[0], replacement, 1)

row('| P5/P6 gate failure evidence before timeout |', '| P5/P6 gate failure evidence before timeout | Root review/qualification + final_train_prepare author / win-naji; PR177 | Source007e/currentPG0/10/9b5c75f2 and independent review885a7128 retained. Actual native seven controls PASS7/0deselected/12.1s, CLEAN/all2488held/removedtrue, archive409e6663. Diagnostic only; full emitted10 scope still required. Bounded .3 exception ended; RouteB hold restored. Original EAE timeoutb98f28db/unknown nodeids preserved; no product repair or phase acceptance. |')
needle = '| P5/P6 gate failure evidence before timeout |'
at = s.index('\n', s.index(needle)) + 1
assert '| P6 native image derivative transport |' not in s
s = s[:at] + '| P6 native image derivative transport | Root01a187fc + final_train_prepare / win-naji | CLAIM source only, codex/p6-si9-native-image-transport: extend original governed root-control with one closed native metadata-derivative case; existing finite child, lock, source receipt, exact public pins and strict DATA judge retained. Author checks open-file ownership/dependencies before edits; PR176 builder remains separate anyio owner. No actual generation/native release/RouterOS action. Next implement qualified input/output custody and controls, then integrate exact frozen PR176, current pre-gate and same batch review. |\n' + s[at:]
row('| Phase 5 full closure |', '| Phase 5 full closure | Root actual failure diagnosis/HTTP/runtime and Claude receiver / win-naji | OPEN. eae207 timeoutRED archiveb98f28db complete; individual failures unknown. Native diagnostic failure reporter PASS7/409e6663 enables later exact diagnosis, not product repair. AnyIO old11 RED2392/2 retained; UTF8 fixed and cold diagnostic2 PASS, current6c8 full11 RUNNING. Claude receiver stage2 revision3 owns genuine debt/protection/startup. Protected PRIMARY/fill/durable/recovery/default/additions/finaltrain/review/merge/deploy/acceptance OPEN. |')
row('| Phase 6 full closure (then 7, then 8) |', '| Phase 6 full closure (then 7, then 8) | Root01a187fc / win-naji | OPEN. Actual four SI9 containers extracted/stopped, source1d observation68ef41ae held; user log capacity4096 complete. Inherited healthcheck blocks role starts. User router-only decision recorded: Windows/UAC path withdrawn; same PR176 native Python metadata derivative underway, Root governed native transport claimed. No actual new image generated. Root roles, isolation, lifecycle, startup, final gates/review/merges/deploy/acceptance OPEN; later phase source work stays with existing owners. |')
old = next(line for line in s.splitlines() if line.startswith('ANSWER 2026-11-12 17:07 UTC TO CLAUDE/ROOT:'))
s = s.replace(old, 'HISTORICAL RELEASE (completed below): ' + old, 1)
message = f'ANSWER {stamp} TO CLAUDE/ROOT: PR177 exact007e native diagnostic completed PASS7/0deselected/12.1s on aarch64 Python3.14.8, receipt CLEAN and all2488 source files held, original run removedtrue. Actual archive409e6663966864ec255362a628bf0286f77744ec62518e734d878d6f00e0d9cc at gate-failure-progress-v1/DIAG-GATE-PROGRESS007-ARM-A. Temporary .3 exception CLOSED; RouteB hold restored. Required full10 affected qualification still pending, original EAE timeoutRED not cured or replayed. CLAIM final_train_prepare as Root native-image transport implementer on new codex/p6-si9-native-image-transport, after own PR177 preserved: only scripts/linux_gate.py, scripts/linux_si9_root_control.py, tests/unit/scaffold/test_linux_gate_router.py and test_linux_si9_root_control.py plus same-fix rules/HANDOFF. Reuse original finite root-control execution/provenance and fixed native parent archive, exclusive owned output, source-before/after join; no pytest test acting as a builder, private SSH or new Windows/Docker process. Check open-file ownership first; stage against exact1d original controls and current007e reporting source, later ordinary-integrate frozen PR176 builder (separate owner). New source/current PG/same integrated review/native controls before actual image generation. Root retains release/judgment and .3 hold. AnyIO current full11 remains running. Both phases OPEN.'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + message + '\n', 1)
summary = '- فحص حفظ تفاصيل الإخفاق نجح في٧ اختبارات على الراوتر، وتطابق المصدر واكتمل تنظيف الفحص. طلب Windows وUAC ملغي ومسجّل؛ نكمل تجهيز صورة الخزنة وتشغيل فحوصها على Linux في الراوتر. لم يبدأ تشغيل أدوار الخزنة، والمرحلتان٥و٦ ما زالتا مفتوحتين.\n'
anchor = '## ملخص للمستخدم (Arabic summary for the user)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + summary, 1)
assert p.read_bytes() == before
p.write_text(s, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=R, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Record native failure controls and claim router image transport'], cwd=R, env=env, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, env=env, check=True)
head = git('rev-parse', 'HEAD')
remote = git('ls-remote', 'origin', 'refs/heads/main').split()[0]
assert head == remote
print('VERIFIED_MAIN', head)
