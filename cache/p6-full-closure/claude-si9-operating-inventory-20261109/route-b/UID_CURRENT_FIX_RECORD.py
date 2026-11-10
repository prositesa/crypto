from pathlib import Path
import subprocess
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1')
def append(p,text):
    f=w/p
    s=f.read_text(encoding='utf-8')
    f.write_text(s.rstrip()+'\n\n'+text+'\n',encoding='utf-8')
rule='RouteB staged/frame test repair (2026-11-10): synthetic final transfers require the original parsed accepted-transfer DATA on the proper transition; a no-ACK fixture must retain exact ownership refusal and missing acceptance. Hostile log mutations must change exactly the original intended payload inside its unique complete frame, updating only the actual emitted line count for insertion. Never let empty-window mutation or a framing rejection stand in for the intended semantic guard. UTF8 is explicit even for ASCII-only fixture bytes. A forked functional daemon inherits the test runner descriptors: measure actual scalar soft/hard/open count and preserve owned stdout/stderr before attributing FD_HEADROOM; never relax selftest/limits or repin unreached state.'
append('AGENTS.md',rule)
append('docs/spec/dev-error-protection.md',rule)
p=w/'docs/spec/mistakes-ledger.md'
s=p.read_text(encoding='utf-8')
mark='|---|---|---|---|---|---|---|'
row='| 2026-11-10 | UID Root helper | Current RouteB fixtures bypassed staged final-transfer acceptance, mutated an empty pre-frame window, and wrote three ASCII-encoded text files | Both current A/B RED14 cases plus step exit; native limited60/1 passes retained | Fixture assumptions not requalified after staged transfer/framed log changes; real Step4 FD_HEADROOM not yet diagnosed | Exact accepted DATA or exact missing/refusal; one original semantic mutation inside complete frame/count; explicit UTF8; scalar owned-child diagnostic only, no FD limit/selftest/state-pin change | PRE-SI9B-BCFDEB5B-A/B; UID_BCF_CURRENT_AB_RED_TRIAGE.json; UID_CURRENT_FIX_SOURCE_PACKET.json |'
s=s.replace(mark,mark+'\n'+row,1)
p.write_text(s,encoding='utf-8')
p=w/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8')
a=s.index('ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: SAME RouteB CLAIM successor')
z=s.index('\n\n',a)
s=s[:a]+'ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: Currentbcf A/B actualRED14cases+step15/CLEAN retained. Exact released TEST-only successor:3UTF8 writes; actual accepted final-transfer DATA plus old noACK exact missing/refusal; original hostilepayloads inside unique fullframes with truthful insertedlinecount. Eleven formerlyfailed pureHOSTDATA subjects returned/no tests imports. Static2GREEN; allnativefunctions/ASTda70b272/135asserts/control bytes EXACTbcf. Step4 firststatus/statepins held: only ownedchild scalar soft/hard/openFD and stdout/stderr pipe capture; FD_HEADROOM cause UNKNOWN/2measurementsUNRUN. Packet UID_CURRENT_FIX_SOURCE_PACKET.json/patch; freeze/push now. Root focusedfailedsubset then2measurements, no7136/60PASS replay; KIT2adc needs exact sourcehash rebind, no window/ACK/phase readiness.'+s[z:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i]='| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | Actualbcf A/B RED14+exit each/CLEAN retained. TEST-only UTF8/stage/frame successor: HOSTfailedDATA11 returned/static2GREEN/nativeASTda70/135 unchanged. Step4 scalar diagnostic only, firststatus/statepins/FDlimits held;2measurementsUNRUN. Root failedscope/native; KIT precise rebind/ACK/window/phase OPEN. |'
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
paths=['tests/unit/deploy/test_si9_route_b_controls.py','tests/unit/scaffold/test_linux_gate_router.py','AGENTS.md','docs/spec/dev-error-protection.md','docs/spec/mistakes-ledger.md','docs/HANDOFF.md']
subprocess.run(['git','add',*paths],cwd=w,check=True)
subprocess.run(['git','commit','-m','test: repair RouteB staged and framed fixture inputs'],cwd=w,check=True)
subprocess.run(['git','push'],cwd=w,check=True)
