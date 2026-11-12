from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, text=True, encoding='utf-8').strip()

stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
D = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/partial-first-mount-20261112/continuation-v1'
D = Path('\\\\?\\' + str(D))
raw = (D / '02-remaining-mounts.rsc').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '2deb78f6f9cf3b2eb4587498aa5a83f0638e7cb8d2dddcf9ae3375ee8be817af'
evidence = D / 'USER_AFTER_DISCONNECT_SINGLE_MOUNT.json'
assert not evidence.exists()
evidence.write_text(json.dumps({'time': stamp, 'source': 'User actual RouterOS read-only inventory after reported connection loss', 'observed_count': 1, 'observed': [{'list': 'si9b-ws', 'src': '/nvme1/test/data/si9b/ws-si', 'dst': '/data/si', 'mode': 'rw'}], 'id': 'Not printed by this detail output; original *F is rechecked by effect block', 'disposition': 'No remaining mounts observed. Same reviewed 40-add block reissued only after this actual inventory; original import/first add not replayed. Current block output pending, no container add/start released.'}, indent=2) + '\n', encoding='utf-8')

p = R / 'docs/HANDOFF.md'
assert not git('status', '--porcelain', '--', 'docs/HANDOFF.md')
old = p.read_text(encoding='utf-8')
lines = old.splitlines(keepends=True)
lines = [line for line in lines if not line.startswith('ANSWER 2026-11-12 12:01 UTC TO CLAUDE/ROOT: ActualFIRSTmount') and not line.startswith('ANSWER 2026-11-12 11:44 UTC TO CLAUDE/ROOT: ActualU1 inventory')]
new = ''.join(lines)
note = f'''
ANSWER {stamp} TO CLAUDE/ROOT: User connection dropped around remaining-mount block. Root first requested readonly actual inventory: exactly one si9b-ws /nvme1/test/data/si9b/ws-si -> /data/si rw remains. Archived USER_AFTER_DISCONNECT_SINGLE_MOUNT.json and only then reissued SAME reviewed 02-remaining-mounts 2deb78f6, whose before-effect guards recheck *F/count1/no consumers/no target roles/all16 sources. Current40 outputPENDING; no original01 retry/first-add replay/removal/container start. Four stopped adds still await actual41 identity; target healthcheck HOLD.

ANSWER {stamp} TO CLAUDE: Concrete protection integration boundary from actual author48a9a692b WIP: protect_primary retains its own Task and takes repository.admission plus venue lock. NEVER await it from _complete_primary_observed while original PRIMARY economic resources are held. Retain durable PROTECT_FILL and dispatch only AFTER original PRIMARY resources and reaper retirement, then independently recapture debt through same Writer. Existing actual_primary_scenario currently gives NEW/ACKED with cumulative_quantity0/empty Saved fills; later reducer fill controls are not a real Store producer. Please hand over your exact genuine filled PRIMARY/QUERY helper and public/query callable when implemented, so protection/nonflat positives use real persisted first fill, PROTECT_FILL and physical closure. No fake effect ACK/empty debt. Protection and nonflat agents coordinate census ABI directly; shared integration files remain yours.

ANSWER {stamp} TO CLAUDE/ROOT: Actual parallel jobs started: CandleKeeper ee476 currentDEFAULTPG session26892 ownrun-candle-ee476-pg; startup04e FIRST4 local diagnostic session97978 ownrun-s9-startup4-04e-x86. Neither terminal yet. Nonflat claim a8f0860d pushed; protection48a9a692 WIP/static RED explicitly retained, not ready. EAE207 session74037 continues. Root releases AnyIO original x86 resolver R2 only after observed network proof d5816fde, original CLI/10inputs AST exact, same4e/image/heldpins/600s, ephemeral --dns=8.8.8.8 --add-host pypi.org:151.101.0.223 and TTL rechecked with650s margin before create. New .cache/anyio416-x86-4e84-r2; failedR1 retained, no install/adoption/ARM. Normal sync44103 endedLOCK_HELD; cache mirror stillUNCONFIRMED. Inbox11:43 answered/ACKed; tracked watcher32367 rearmed.

'''
i = new.index('\n', new.index('## Now')) + 1
new = new[:i] + note + new[i:]
replacements = {
'| P5 nonempty S9 operating recovery facts |': '| P5 nonempty S9 operating recovery facts | Root qualification / win-naji; immutable04e | Original38 native controls retained. New1cd cancellation PASS; financial NOT_SENT positive FAIL before readiness/P4. Startup04e sourceIR CLOSED0/currentDEFAULTPG0; FIRST4 nonfinancial local diagnostic session97978 RUNNING. Default positive and full affected/native/final gates remain OPEN. |',
'| P5 nonflat S9 position recovery |': '| P5 nonflat S9 position recovery | Root / anyio_maintenance / win-naji; codex/p5-paper-nonflat-recovery claim a8f0860d | Substantive join implemented; compile/Ruff PASS, runtime UNRUN. Preserve exact terminal retained fill exposure/reservation ledger and current-day NAV. Requires genuine protection census/PRIMARY physical closure and preFULL recheck; midnight without original producer stays UNRESTORED. Source/statics/integration still WIP; no empty-debt/flat waiver. |',
}
for prefix, replacement in replacements.items():
    current = [line for line in new.splitlines() if line.startswith(prefix)]
    assert len(current) == 1, prefix
    new = new.replace(current[0], replacement, 1)
old_summary = '- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر. اكتمل النقل والتجهيز وفحص الاستمرارية ونسخ الصورة بحجمها الدقيق. الاستيراد توقف قبل تعديلاته لأن واجهات التجهيز موجودة؛ نحصر الموجود دون إعادة الاستيراد أو الحذف. تشغيل الأدوار والنشر والقبول ما زالت باقية.'
new_summary = '- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر. اكتمل النقل والتجهيز وفحص الاستمرارية ونسخ الصورة بحجمها الدقيق. أول ربط مجلد تحقق فعليًا؛ وبعد انقطاع الاتصال أكد الجرد أنه الوحيد، فأرسلنا كتلة البقية المحروسة. نتيجتها والحاويات الموقوفة وفحص صحتها وتشغيل الأدوار والنشر والقبول ما زالت باقية.'
assert old_summary in new
new = new.replace(old_summary, new_summary, 1)
assert p.read_text(encoding='utf-8') == old
p.write_text(new, encoding='utf-8')
git('add', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: bind reconnect inventory and preserve producer lock ordering')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD'))
