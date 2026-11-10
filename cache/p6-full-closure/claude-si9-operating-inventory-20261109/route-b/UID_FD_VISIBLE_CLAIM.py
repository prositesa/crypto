from pathlib import Path
import subprocess
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1')
p=w/'docs/HANDOFF.md'; s=p.read_text(encoding='utf-8')
a=s.index('ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: Currentbcf')
z=s.index('\n\n',a)
s=s[:a]+'ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: CLAIM BEFORE SOURCE on clean e36 for Root-approved finiteFD diagnostic. Actualfocused14PASS/CLEAN/ebe53/full2508rawproof retained; oldwholebcfA/BRED unchanged. Own ONLY _step4_serve exact3scalar parse/emit/return DATA and NEW128ownedpipepressure control; originalrawfork/1024/900/60+30/statepins/oldasserts held. No exec rewrite or parent/unownedFD close. Currentproposal3ec2/source-only; successfulscalar capture visibility repaired before new2+pressure diagnostic byRoot -rP. No authorimports/tests/PG/native; source/static/inverse packet next. KIT2adc source rebind/actualmode/U1/ACK/window/phase remainOPEN.'+s[z:]
lines=s.splitlines()
lines[8]='- نجحت الحالات الأربع عشرة المحددة، مع بقاء سبب رفض FD في الفحص الكامل السابق مفتوحًا. نضيف قياسًا ظاهرًا وضابط ضغط مملوك فقط، دون تغيير حدود المنتج أو إعادة الناجح.'
for i,line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i]='| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | CLAIM visible3scalar+128ownedpipe diagnostic only frome36;14focusedPASS/CLEAN retained, wholebcfRED not upgraded. Source limits/pins/rawfork/oldasserts held; no exec/newauthority. Root newfocusedmeasurements; KIT ACK/window/phase open. |'
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
rule='FD measurement visibility (2026-11-10): a successful test hiding its returned child diagnostic has not supplied observed scalar values. Render only the exact typed bounded scalar record and use the existing passed-output reporting option for the focused diagnostic. Reproduce fork inheritance with explicitly test-owned descriptors and close only those in finally; no ambient descriptor closure, FD-headroom waiver, limit change or historical-cause claim from a fresh low-pressure pass.'
p=w/'AGENTS.md'; p.write_text(p.read_text(encoding='utf-8').rstrip()+'\n\n'+rule+'\n',encoding='utf-8')
p=w/'docs/spec/mistakes-ledger.md';s=p.read_text(encoding='utf-8');mark='|---|---|---|---|---|---|---|';row='| 2026-11-10 | UID Root helper | Step4 scalar diagnostic was captured in returned data but not exposed when focused tests passed | Actual14PASS retained but old whole FD_HEADROOM cause remains unknown | Passed pytest capture is hidden by default | Exact typed three-scalar parent emission plus -rP focused diagnostic; owned128pipe pressure control before any isolation repair, no product limits/pins changes | UID_E36_FAILED14_RESULT.json ebe53f3e; UID_STEP4_FD_FINITE_PROPOSAL.json3ec2ad7a |';p.write_text(s.replace(mark,mark+'\n'+row,1),encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md','AGENTS.md','docs/spec/mistakes-ledger.md'],cwd=w,check=True)
subprocess.run(['git','commit','-m','docs: claim bounded Step4 FD visibility diagnostic'],cwd=w,check=True)
subprocess.run(['git','push'],cwd=w,check=True)
