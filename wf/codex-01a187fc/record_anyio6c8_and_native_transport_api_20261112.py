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
relative = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/cold-risk-repair-v1/capture-boundary-v1/PRE-ANYIO-OBSERVER6C8-A'
ep = Path('\\\\?\\' + str(R / relative / 'ROOT_ACTUAL_RESULT.json'))
raw = ep.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '8d85d343c914372d80b3c85464e816987835d905aa9f891b9fbbf71f006465d5'
result = json.loads(raw)
assert result['exit'] == 0 and result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert result['outcomes'] == {'passed': 2394, 'skipped': 1} and not result['failures']
assert result['scope']['delta'] is False and len(result['scope']['required']) == 11
assert result['included_RAW_and_all_metadata_before_after_exact']
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def replace_row(prefix, replacement):
    global s
    rows = [line for line in s.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1, prefix
    s = s.replace(rows[0], replacement, 1)
replace_row('| P5 native HTTP cancellation cleanup |', '| P5 native HTTP cancellation cleanup | Root source/qualification / win-naji | AnyIO4.16 approved; x86 resolver57 report9b44 retained. Current6c8 full11 affected A PASS2394 +1 original router-only skip, zero failures/deselected,1883.8s/CLEAN/all2489 RAW/index held, archive8d85d343. Prior63RED2392/2 preserved: UTF8 repaired; cold original cause UNKNOWN, no product cure inferred from passing original-frame observation. Native helper410529/review7da85/new10+retained10 c1bb81bb held. ARM resolution/coherent lock adoption/current native regression/finaltrain OPEN. |')
replace_row('| P6 native image derivative transport |', '| P6 native image derivative transport | Root01a187fc + final_train_prepare / win-naji | ACTIVE source lease on codex/p6-si9-native-image-transport, approved closed si9b-nohc-build case and separate DATA grammar. Fixed parent9d92/168741376, Root captured dataID5+xfer/tarID9+six source pins, fresh run-derived /data/si9b-nohc-<32hex>, held nofollow FD custody, original600s physical timer through parent post-check and retirement. Existing RouteB schema/oracle unchanged. PR176 pure builder separate owner; native05d review found original O_NONBLOCK omission, fixing before PG/runtime. No generation/native release/RouterOS action. |')
row = next(line for line in s.splitlines() if line.startswith('| Phase 5 full closure |'))
assert 'current6c8 full11 RUNNING' in row
s = s.replace(row, row.replace('current6c8 full11 RUNNING', 'current6c8 full11 PASS2394/1 original router-only skip/CLEAN8d85d343; native compatibility still pending'), 1)
message = f'ANSWER {stamp} TO CLAUDE/ROOT: Current6c8 full tool-chosen11 affected Linux A completed PASS2394/1 existing router-only SI5 latency skip/0deselected/0failures,1883.8s. Original receipt CLEAN and all2489 public RAW/index before-after exact; archive8d85d343c914372d80b3c85464e816987835d905aa9f891b9fbbf71f006465d5 at capture-boundary-v1/PRE-ANYIO-OBSERVER6C8-A/ROOT_ACTUAL_RESULT.json. Original risk observation valid43require/12fresh/1run/codesempty; prior cold-risk cause remains UNKNOWN, no guessed product cure. OldRED2392/2 retained. No ARM resolver/adoption/whole-phase acceptance; Root now0 Docker slots. ACCEPT native transport concrete new si9b-nohc-build separate DATA grammar, fixed parent path/digest and captured dataID5+xfer/tarID9+six source pins. Destination /data/si9b-nohc-<32hex> derives from original run identifier plus canonical request hash; original600s timer covers child and parent checks, original physical retirement and source receipt remain. No xfer/opaque mutation or Windows/Docker builder. Native05d PR176 source-only review caught omitted original O_NONBLOCK before fstat; author repairing genuine FIFO refusal in same source lease before PG/tests, original05d evidence retained. No actual new image or role start. Both phases remain OPEN.'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + message + '\n', 1)
summary_prefix = '- كلاودي يكمل نتائج أوامر PAPER وربطها ببدء التشغيل؛'
summary_rows = [l for l in s.splitlines() if l.startswith(summary_prefix)]
assert len(summary_rows) == 1
s = s.replace(summary_rows[0], '- كلاودي يكمل نتائج أوامر PAPER وربطها ببدء التشغيل. الفحص الحالي لكل الأجزاء المتأثرة بتحديث AnyIO نجح في٢٬٣٩٤ اختبارًا على Linux، مع بقاء اختبار زمن استجابة مخصص للراوتر. المصدر مطابق، والإخفاقان السابقان محفوظان؛ أصلحنا الترميز، وسبب إخفاق المخاطر الأصلي غير محسوم. تأهيل التحديث على الراوتر واعتماده باقيان. تجهيز صورة الخزنة صار مخصصًا لـLinux في الراوتر، والحاويات الأربع ما زالت موقوفة. مسار الأمر المحمي ثم حفظه وإعادة التشغيل واستعادته لم يُقبل كاملًا بعد.', 1)
assert p.read_bytes() == before
p.write_text(s, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=R, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Record current AnyIO affected pass and native image transport boundary'], cwd=R, env=env, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, env=env, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
print('VERIFIED_MAIN', head)
