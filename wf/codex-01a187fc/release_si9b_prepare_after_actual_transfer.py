from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
AE = B / 'governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1'
D = B / 'current-coherent-6a24/postserve-repair/r2/image-data-rebind'
def io(p):
    assert p.is_relative_to(R) and p.is_absolute()
    return Path('\\\\?\\' + str(p))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain', '-uno').strip()
raw = io(AE / 'actual-original-api-transfer-v1/OUTER_RESULT.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'a898cd1ff0da5a6697fb061a25a74833781c529ea251b76499b6a18d422d1c83'
actual = json.loads(raw)
assert actual['exit'] == 0 and actual['public_source_candidate_default_before_after_held']
post_raw = io(AE / 'actual-post-original-id-join-v1/ROOT_ACTUAL_RESULT.json').read_bytes()
post = json.loads(post_raw)
assert post['exit'] == 0 and post['status'] == 'ACTUAL_ORIGINAL_IDS_FILES_JOINED_DATA_ONLY'
assert post['source_before_after_held']
post_sha = hashlib.sha256(post_raw).hexdigest()
launcher = R / '_wf/codex-01a187fc/run_si9b_prepare_current_once.py'
launcher_raw = launcher.read_bytes()
compile(launcher_raw, str(launcher), 'exec')
release = {'status': 'ROOT_RELEASE_ONE_ORIGINAL_GOVERNED_NATIVE_PREPARE_AFTER_ACTUAL_FILE_JOIN', 'created_utc': datetime.now(timezone.utc).isoformat(), 'source_head': '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea', 'transfer_result_sha256': hashlib.sha256(raw).hexdigest(), 'post_join_sha256': post_sha, 'launcher_sha256': hashlib.sha256(launcher_raw).hexdigest(), 'case': 'si9b-prepare', 'original_seconds': 600, 'qualification': 'ROUTE_B_NATIVE_OBSERVATION_ONLY', 'original_source_review_and_335x86_335native_reused': True, 'window': 'TRADER-TEST .3 HELD BY ROUTE B; no other native/SSH/.4/.5 role jobs; existing window continues', 'effects': 'Only original source-pinned test layout/ownership record, original tar hash and O0 gather; no RouterOS/RSC/container role start', 'next': 'Archive actual original native result; judge PREPARED/tar9d92/168741376/01c76/layout/original IDs before giving any U1 command', 'both_phases': 'OPEN'}
out = io(D / 'ROOT_ACTUAL_PREPARE_RELEASE.json')
assert not out.exists()
out.write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
entry = f'ANSWER {stamp} ROOT ACTUAL FILE TRANSFER COMPLETE AND PREPARE RELEASE: Original80999 terminal0/a898cd1f at01:10:16Z: BOTH declared public fixtures deployed through original selected deploy, source/default/candidate held, finalsync0 (stateup202/down0/conflict0;18447deletionsREFUSED unchanged policy; five existing routerdrifts retained). Independent actual read-only original3directory-ID join exit0/{post_sha}: exactoriginaldata/xfer/kit beforeafter, tar metadata168741376/0644/nlink1 no body read, RSC15257/c76 boundedhash, four sidecars absent. No RSC/RouterOS/role start occurred. Root RELEASE ONE original governed si9b-prepare on current1d/d6c source after335local+335native/PG/source-review reuse, original600s, exactfixture root/layout preparation+fulltarhash+O0 only; ROOT_ACTUAL_PREPARE_RELEASE.json binds launcher. TRADER-TEST .3 HELD BY ROUTE B continues; no othernative/.4/.5 role/SSH jobs. Actual PREPARED/O0 must be judged before user U1 imagecopy/create-stopped; no requested user command yet. P5 newintegratedeae54604/treea370/packetfc1d contains exactqualifiedf407 runner patch only above f488; currentPG exec40843 in progress, formalfullaffectedlocalA next. AnyIOmaintenance humananswerpending. Bothphases OPEN.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
rows = {
 '| P6 sync/deploy mutex lifecycle |': f'| P6 sync/deploy mutex lifecycle | Root / win-naji | Current3a8 qualification1914+20 retained. Actualoriginaltwo-fileoperation80999 exit0/a898; actualpostoriginalIDjoin exit0/{post_sha[:12]}, no sidecars, RSCc76/tar metadata exact. Transfer boundedCOMPLETE, notphase6. Finalsync0/up202 with18447deletions refused; currentlatermirror not implied. No repeat. Next governed1d prepare/O0 under SAME RouteBwindow, no user role start. |',
 '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |': '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners | Root actual native qualification / win-naji | Current1d source/PG/335local+335native and image9d92 static23 held. Original2-filetransfer accepted a898 + actualoriginalIDpostjoin; Root released FIRST original governed si9b-prepare600s/O0 only. .3 RouteB window held. Actual PREPARED/fulltarhash/layout before user U1; U1 STOPPED/health/IDs and subsequentroleprotocol/fullRoot/SafeBox/release/full6 remain OPEN. |',
}
for prefix, replacement in rows.items():
    hits = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(hits) == 1, prefix
    text = text.replace(hits[0], replacement, 1)
text = text.replace('محاولة نقل ملفّي التجهيز الحالية ما زالت تعمل ولم تُقبل نتيجتها بعد؛', 'نقل ملفّي التجهيز اكتمل والتحقق من هويات المجلدات والملفات نجح؛ التالي التجهيز الأصلي وفحص الصورة على الراوتر قبل أوامر الإنشاء؛', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('diff', '--check')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: accept actual fixture transfer and release governed prepare')
git('push', 'origin', 'main')
print(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'post_sha256': post_sha, 'release_sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))
