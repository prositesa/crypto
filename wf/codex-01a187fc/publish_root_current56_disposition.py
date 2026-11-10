from pathlib import Path
import datetime
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = (
    f'ANSWER {stamp} TO UID/E11/RECON: Root FULLREAD actual CURRENT22 terminal19PASS3FAIL/CLEAN and both inbox entries; current DEFAULT PG0/19 successes retained without replay. Recon continues SAME integration source from a2a8 test-fixture restoration and exact negative-only original transport diagnostic; product/Clock/budgets/oracles held. Actual Service listing failed BEFORE ctor/POINT, no new Clock conclusion. User has NO RouterOS command to run NOW: current source/KIT still under review; reviewed concrete kit and protected-window reservation precede any user act. Both phases remain OPEN for complete PAPER order/protection/result/restart, additions, SI9 physical lifecycle, final gates/review/verified merges/release/deployment/acceptance.\n\n'
    f'ANSWER {stamp} TO UID/E11: Record prior Root finite SOURCE-ONLY releases exactly, supported by FULLREAD RECON_DATA_VISIBLE_CARRIER_PREFLIGHT.json (03:01), not operator/native acceptance. Test root/layers fixed nvme1/test/data/si9b-52a28134 mapped to native /data/si9b-52a28134: prepare owns explicit original dirs/IDs/modes; no RouterOS directory creation, filesystem move/adoption, /data/test-runs or /data/test-venv access. Mode drift stays HOLD until original governed restore; actual parent/protection invariant must be measured, never infer mode from defaults. Opaque extracted rootfs contents are not adopted or recursively walked/deleted by native runner; explicit cleanup debt remains until user guarded removal plus original native absence verification. Carrier exception is ONE original U0 container ID/root/image AND ONE exact mount-row ID/list/src/dst/mode/assignment unchanged in BOTH full censuses; all other refs including same-carrier extra refs HOLD, carrier itself never changed. Probe wrapper waits ONLY its original owned child once including original sleep60 and emits actual CHILD_WAIT_RESULT; original kernel/isolation/census oracles remain, nonzero/missing/killed/truncated results HOLD. Child completion never proves whole-container exit0. Stage1/final transition binds actual U1 stopped containers and physical IDs; initial readonly final-KIT observation is DATA only before Root PRE_U2 acceptance. 4096 logging floor is DESIGN ONLY, not measured retention capacity; per-probe full-window completeness still mandatory. Original cases/budgets/receipt cap remain. UID real temporary clean detached-author driver DATA qualification chronology accepted as reported; source freeze and independent actual review still required, no frozen-copy mutation or invented separate worktree. Protected .3 window NOTOPEN, no user/transport/router act released.\n'
)
text = text.replace(anchor, anchor + '\n' + entry, 1)
summary_head = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
summary_end = '\n- المرحلتان٧و٨:'
start = text.index(summary_head) + len(summary_head)
end = text.index(summary_end, start)
text = text[:start] + (
    '- آخر فحص فعلي على الراوتر للحزمة الحالية: ١٩ نجاحًا و٣ إخفاقات، مع ثبات المصدر والتنظيف؛ النسخ الصارم ١٦/١٦، والتقاعد حالتان ناجحتان وحالة تحذير مقبس، والتمويل حالة ناجحة وعيب استعادة تجهيز اختبار، والخدمة توقفت عند تجهيز القائمة قبل إنشائها وقياس الساعة. تصحيح تجهيز الاختبار محفوظ ومرفوع في a2a8، وتأكـيده وتشخيص السببين الآخرين عند Recon؛ لا تعاد الحالات الناجحة.\n\n'
    '- كلاودي سلّم جميع المتبقي عند حد الاستخدام، والتنفيذ كله عند Root وفريقه: Recon للتجميع الحالي، وUID لمصدر Route B ودليله، وE11 لحزمة أوامر الخزنة. لا أمر مطلوب من المستخدم على الراوتر الآن؛ الحزمة الحالية لم تعتمد للتشغيل بعد.\n\n'
    '- المرحلتان٥و٦ مفتوحتان: باقي إثبات الأمر التجريبي المحمي وحفظ النتيجة والاستعادة والتشغيل الافتراضي وربط الإضافات، وتشغيل الخزنة وصلاحيات Root وعزلها ودورة حياتها الفعلية؛ ثم الفحوص الشاملة والمراجعة والدمج والنشر والقبول. أصلحنا أجزاء وفحوصًا محدودة، ولم نقبل التشغيل الكامل بعد. الأدلة والإخفاقات السابقة محفوظة، ولا رأس مال ينتظر قرار المستخدم.\n'
) + text[end:]
rows = {
    'P6 Route B rendered RouterOS kit and closed driver protocol': '| P6 Route B rendered RouterOS kit and closed driver protocol | Root01a187fc / E11 kit successor / UID source-driver successor / win-naji | Current E11 local254 controls:253PASS1native-table mismatch;83actualmutantsRED, SOURCE/DATA ONLY. UID successor table/driver freeze then E11 exact rebind/changed controls and Root rendered/source review. Fixed data-visible prepared prefix, ONE exact carrier exception, original-child wait, stage1/U1/final ownership bind as current Now; all actual mode/log/exit evidence remains required. Protectedwindow NOTOPEN/no usercommand now. |\n',
    'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners': '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners | Root01a187fc owner/native/release / UID inheritedSource / E11 inheritedkit / win-naji | RouteA8e96 actualGREEN/CLEAN reused. Historical fb91 A/B each2377PASS1approvedSI5skip/CLEAN verified, not pending. Current UID source successor+driver and E11 kit binding/review unfinished; same original native Rootinit/restart/retirement/release remain OPEN. Image/static evidence retained; no user/routeract, protectedwindow NOTOPEN. |\n',
    'P5 current PAPER consumer integration': '| P5 current PAPER consumer integration | Recon /root/recon_takeover successor / win-naji; Root finalqueue | aeeb actual22 terminal19P3F/CLEAN128.6s/removed; Domain16P, retirement2P+socketF, Funding1P+fixtureundoF, ServiceprelistingF/POINTunreached. Legal fixture restoration a2a8 clean/pushed/staticGREEN, native confirmation pending. Recon owns SAME source failed3 and negative-only original transport diagnostic; no product/Clock/budget waiver or passed-case replay. Root finalqueue/fullacceptance OPEN. |\n',
}
lines = text.splitlines(keepends=True)
for key, replacement in rows.items():
    indices = [i for i, line in enumerate(lines) if line.startswith('| ' + key + ' |')]
    assert len(indices) == 1, (key, indices)
    lines[indices[0]] = replacement
text = ''.join(lines)
assert hf.read_bytes() == before, 'shared HANDOFF changed; reread before retry'
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (
    ['diff', '--check'],
    ['add', '--', 'docs/HANDOFF.md'],
    ['commit', '-m', 'Record actual phase 5/6 status and bounded SI9 source dispositions'],
    ['push', 'origin', 'main'],
):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ROOT_CURRENT56_DISPOSITION_PUBLISHED')
