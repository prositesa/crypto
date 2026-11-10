from pathlib import Path
import subprocess
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1')
p=w/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8')
start=s.index('ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: Actual637delta61')
end=s.index('\n\n',start)
claim='ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: SAME RouteB CLAIM successor before repair on cleanbcfdeb5b. Actual current A/B PRE-SI9B-BCFDEB5B both RED/CLEAN:14 failedcases plus step-exit=15findings each; original60boundedPASS/tinyfailed1PASS retained. Read raw14 causes:3ASCIIwrites; staged-transfer synthetic fixture4; framed-log mutation fixture7; actualStep4 FD_HEADROOM2 (serve/statepins NOT repinned). Diagnose exact inheritedchildFD cause before any product/limit change. Narrow owned fixture/encoding repairs only after causal source proof; no PG/native/oldpass replay. KIT2adc/review24faa immutable source-only; any Source delta needs reviewed rebind, no protectedwindow/useract.'
s=s[:start]+claim+s[end:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i]='| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | CLAIM currentbcf A/B actualRED14cases+exit each/CLEAN; preserve60boundedPASS+tiny1PASS. Diagnose staged/log fixture/UTF8 and actualFD_HEADROOM before narrow repair; no pin/limit waiver or native. KIT2adc source-only review closed; final source/gates/window/ACK open. |'
lines[8]='- فحصا RouteB الحاليان فشلا في١٤ حالة لكل جزء مع حفظ المصدر؛ يجري تشخيص مقدمات الاختبارات ورفض FD_HEADROOM قبل أي تصحيح. النتائج المحدودة السابقة محفوظة، ولا قبول مرحلة أو إجراء على الراوتر.'
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','docs: claim current RouteB RED causal repair'],cwd=w,check=True)
subprocess.run(['git','push'],cwd=w,check=True)
