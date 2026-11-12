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
N = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/no-healthcheck-variant-v1/native-python-v1/review-repair-v1'
N = Path('\\\\?\\' + str(N))
raw = (N / 'DIAG-NOHC-EA89-ALL66-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '8f8b18d821ce423ce227179bffb5c6cff6557752302c1271b0b55d5601809356'
actual = json.loads(raw)
assert actual['outcomes'] == {'passed': 66} and not actual['failures'] and not actual['skips']
assert actual['exit'] == 0 and actual['deselected'] == 0 and actual['seconds'] == 4.3
assert actual['machine'] == 'aarch64' and actual['python'] == '3.14.8'
assert actual['router']['removed'] is True and actual['router']['stale_lock'] == '' and actual['router']['swept'] == []
assert actual['pack']['files'] == 2514 and actual['pack']['skipped'] == 0 and actual['pack']['refused'] == {}
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
pg_raw = (N / 'current-pregate-ea89/RESULT.json').read_bytes()
assert hashlib.sha256(pg_raw).hexdigest() == '32167d8c6db78e4a6d66d3bd52f2025919825c61c65416ff97c8d7c95a889def'
pg = json.loads(pg_raw)
assert pg['exit'] == 0 and len(pg['actual_affected_paths']) == 64 and pg['included_RAW_and_all_metadata_before_after_exact']
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
row_prefix = '| P6 SI9 image without inherited healthcheck |'
rows = [line for line in s.splitlines() if line.startswith(row_prefix)]
assert len(rows) == 1
s = s.replace(rows[0], '| P6 SI9 image without inherited healthcheck | Root qualification; anyio_maintenance source; SAME s9_completion review / win-naji; PR176 | Selected native Python ea89/freezeefe54650, independent CLOSED0 cda19d59/currentPG0/64/32167d8c. Actual native diagnostic PASS66/0other/4.3s/aarch64 Python3.14.8/CLEAN/all2514held/run removedtrue, archive8f8b18d8. Bounded .3 exception CLOSED, RouteB hold restored. Original05d OPEN2 fixed, Windows/UAC withdrawn. Full affected combined qualification and actual derivative/kit/stopped import/HC/role acceptance OPEN; no actual image generated. |', 1)
line = f'ANSWER {stamp} TO CLAUDE/ROOT: Native selected image writer ea89 controls completed PASS66/0failed/0skip/0deselected,4.3s,aarch64 Python3.14.8; original receipt CLEAN/all2514 source held/pack skipped0/refusedempty, original run removedtrue/no stale lock or sweep. Archive8f8b18d821ce423ce227179bffb5c6cff6557752302c1271b0b55d5601809356 at no-healthcheck-variant-v1/native-python-v1/review-repair-v1/DIAG-NOHC-EA89-ALL66-ARM-A. Current defaultPG0/64/sourceheld32167d8c and SAME reviewcda19d59 complete. Temporary .3 exception CLOSED; original RouteB hold resumes. Native66 is diagnostic component evidence, not full64 or actual image/role acceptance. Source/native path has no Windows/UAC dependency; old Windows62 never ran and stays withdrawn. Finaltrain has substantive original root-control plumbing written, next causal controls/statics/frozen integrated source; no actual derivative generation or RouterOS step released. P5 current11 PASS2394/1 original native-onlyskip retained; Claude receiver/default PAPER path and full5/6 acceptance remain OPEN.'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + line + '\n', 1)
prefix = '- فحص حفظ تفاصيل الإخفاق نجح في٧ اختبارات على الراوتر،'
summary_rows = [l for l in s.splitlines() if l.startswith(prefix)]
assert len(summary_rows) == 1
s = s.replace(summary_rows[0], '- أداة تجهيز صورة الخزنة اجتازت٦٦ اختبارًا على الراوتر ARM64، مع تطابق المصدر وتنظيف الفحص. مراجعة المصدر والفحص الساكن ناجحان. طلب Windows وUAC ملغي ومسجّل؛ ربط التجهيز الفعلي على الراوتر قيد التنفيذ، ولم تُولَّد الصورة الجديدة أو تبدأ أدوار الخزنة بعد. المرحلتان٥و٦ ما زالتا مفتوحتين.', 1)
assert p.read_bytes() == before
p.write_text(s, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=R, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Record all 66 image writer controls passing natively on router'], cwd=R, env=env, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, env=env, check=True)
current = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == current
print('VERIFIED_MAIN', current)
