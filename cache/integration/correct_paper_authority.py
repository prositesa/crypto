from datetime import datetime, timezone
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
def git(*args):
    return subprocess.check_output(['git', *args], cwd=root, text=True, encoding='utf-8').strip()

assert git('status', '--porcelain') == '', 'main must be clean; preserve concurrent work'
head = git('rev-parse', 'HEAD')
paths = [root/'docs/HANDOFF.md', root/'AGENTS.md']
before = {p: p.read_bytes() for p in paths}
texts = {p: before[p].decode('utf-8') for p in paths}
h = paths[0]
s = texts[h]
now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
answer = (
    f'ANSWER {now} TO CLAUDE/E11/ROOT: CORRECTION PAPERcapital is NOT waiting for a new user decision. '
    'Existing readme-answers account-setup107-114, P4defaults151 and RULES-PRECEDENCE resolved2 '
    'already delegate program leverage/margin selection within approved risk limits and PAPER engineering defaults; '
    'starting equity10000USD already approved. Earlier Root optional collateral/leverage question was unnecessary '
    'as an acceptance blocker; no new financial numbers or LIVE approval inferred. Missing work is actual '
    'capital/policy/FinancialSource/GR1 composition and source-qualified funding facts, NOT a real-money deposit '
    'for PAPER. Root owns this contract/decision preflight; UID reads existing policy/source only; E11 keeps '
    'profile/loan source149. No new mandatory manual form; any exact derivation must follow original policy and '
    'actual market facts, missing facts remain HELD. Rule66 prevents recurring false-decision blockers. '
    'Current149 b89/439c profile17 nativeUNRUN/currentPG162 STATIC GREEN; Root nonauthor review next. '
    'UID13435f2 hostfcntl BEFORETARGET/all10 nativeUNRUN and Source156close physical wiring active; '
    'RootDocker0/router0 while Claude8Docker/7ARM exclusive. Sync10377 pending existing lock, no override. '
    'ACK separateCodexP78 05:19 claim: preserve its exclusive build_claude_bundle/test lease; Root5/6 takes neither file.'
)
marker = '## Now (current entries only)'
assert s.count(marker) == 1
s = s.replace(marker, marker+'\n\n'+answer, 1)
replacements = {
    'PAPERcapitalpreference pendinguser, no inventedleverage/collateral or additionalcapitalquestion.':
    'PAPERcapital interpretation corrected in current authority entry: existing user delegation applies, no new decision blocker.',
    'PAPERcapitalpreferencependinguser; independentprofile/funding/source workcontinues.':
    'PAPERcapital decision-blocker claim superseded by current authority correction; actual composition/funding/source work continues.',
}
for old,new in replacements.items():
    assert s.count(old) == 1, (old,s.count(old))
    s = s.replace(old,new)
old_summary = next(x for x in s.splitlines() if x.startswith('- PAPER: الساعة'))
new_summary = '- PAPER: رأس المال التجريبي١٠٬٠٠٠ دولار واختيار البرنامج للرافعة والهامش داخل الحدود مفوّضان سابقًا؛ لا توجد موافقة جديدة معلّقة على المستخدم. المتبقي ربط السياسة وبيانات الحساب ومعدلات التمويل الفعلية وبدء الحساب من الصفر. التفعيل الأصلي٥٠٠مللي ثانية اجتاز فحصه، ومصدر مواصفات السوق الجديد اجتاز الفحص الساكن؛ فحصه علىLinux والربط والقبول الكامل باقيان.'
s = s.replace(old_summary,new_summary,1)
row = '| P5 PAPER capital/funding composition | Root01a187fc / UID readonly policy preflight / E11 profile149 | CLAIMED contract/source preflight under P5d89/MVa7 and existing delegation; USD10000 approved, no new user decision/manual form or real deposit required for PAPER. Derive leverage/collateral from original risk policy and actual scoped facts; exact producer/FinancialSource/GR1 runtime consumption and distinct funding facts OPEN. No new financial numeric default, LIVE authorization, native or phase acceptance. |'
assert '| P5 PAPER capital/funding composition |' not in s
anchor = next(x for x in s.splitlines() if x.startswith('| P5 PAPER MARKET_LOT_SIZE fidelity |'))
s = s.replace(anchor, anchor+'\n'+row,1)
texts[h] = s
a = paths[1]
s = texts[a]
assert '  (66)' not in s
anchor = '- Live coordination between assistants (user 2026-11-07'
assert anchor in s
lesson = (
    '  (66) Before asking for a product decision or reporting a user-dependent blocker, qualify the\n'
    '  existing answers, precedence and delegated defaults against the original producer contract.\n'
    '  Missing composition code is implementation debt, not a new user decision. Never require a new\n'
    '  manual setup or real deposit for PAPER when existing policy already delegates its configuration;\n'
    '  preserve approved limits, actual market facts and separate LIVE authorization.\n'
)
s = s.replace(anchor,lesson+anchor,1)
texts[a] = s
assert git('rev-parse','HEAD') == head and git('status','--porcelain') == ''
assert all(p.read_bytes()==before[p] for p in paths), 'concurrent file update; reread'
for p in paths:
    p.write_bytes(texts[p].encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=root,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md','AGENTS.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','Correct PAPER capital authority and remove false decision blocker'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(git('rev-parse','HEAD'))
