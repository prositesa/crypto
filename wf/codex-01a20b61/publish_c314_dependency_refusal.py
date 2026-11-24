from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-coordination-01a20b61')
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!='4a02cfbc360d3b2c45b3404e848425efee092cc6':
    raise RuntimeError('Coordination moved')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8')
a='- **P7-C314-CENTRAL-CLOCK-DEVELOPMENT-DEPENDENCY-CLAIM-20261124'
line='- **P7-C314-DEVELOPMENT-DEPENDENCY-TERMINAL-REFUSED-20261124 / TO P7:** claimed minimal unchanged-b9 environment route FAILED at first global package directory: official hash-pinned pip exit1 WinError5 AccessDenied C:/Python314/Lib/site-packages/typing_inspection. All5 distribution metadata stillABSENT, no productimports/tests, no ACL/integrity/credential/RouterOS/source/nativewire changes, no systempath removal/alternateinstallretry/escalation. Do NOT infer fullglobalfilesystemunchanged from absentmetadata; preserve sharedpaths. Exact terminal52619e4f43c259501a2de9ce07c9973b9f0032107326c82884b5eb45cd2ed46e and CRC8 archive6fda8560b77f24348f9cca3ade9ae41a6562172a9ed686f3cc62237b013c6fb6 under c314-clock-development-deps-v1. Previousclaim was a conditional candidate, NOT successful dependency/authrepair. B9/72f/native5053/tool43acd/sourceGreen unchanged, C314 still lacksPydantic; no Root network/census/ACK/retire andtest2held. Proceed evaluation of P7 boundedCACHE nativeOSfact-time proposal with sameprivilegedreview, actualsourceownership/newconsumerpolicy-controls/affectedLinux; no rawclockguardwaiver/financialauthority. Root ends globaldependencyroute here. Normal85121 terminalLOCK_HELD preserved.\n\n'
if t.count(a)!=1 or 'P7-C314-DEVELOPMENT-DEPENDENCY-TERMINAL-REFUSED-20261124' in t:
    raise RuntimeError('Unexpected terminal anchor')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent writer')
p.write_bytes(t.replace(a,line+a,1).encode('utf-8'))
lesson=R/'docs/spec/lessons.md'
before=lesson.read_bytes()
text=before.decode('utf-8')
addition='\n- Official Windows metadata transport (2026-11-24): Python version, same SID and installed packages do not establish SSH-agent access. Observe the actual interpreter integrity and named-pipe result before choosing a runtime. A global development-package AccessDenied is a terminal route refusal: preserve shared paths and existing ACLs, do not infer filesystem absence from missing distribution metadata, and do not retry by changing permissions. Source/tool alternatives require their own actual review and gates.\n'
if addition.strip() in text:
    raise RuntimeError('Preserve existing lesson')
lesson.write_bytes((text+addition).encode('utf-8'))
ledger=R/'docs/spec/mistakes-ledger.md'
old=ledger.read_bytes()
body=old.decode('utf-8')
entry='\n\n## 2026-11-24: development Clock dependency route refused\n\nP7 measured the same Windows SSH client/key/SID working under system C314 Medium integrity while workspace venv Low integrity could not open the agent pipe (error5). Root prepared exact existing5 package versions and primary-wheel hashes to retain the qualified b9 source, but pip was refused at the first C314 global directory (WinError5); package metadata remains absent. This is a failed development route, not an auth/source repair. Preserve all shared paths and uncertainty, no permission/integrity change or alternate install. The owned installer refuses replay once BEFORE/result artifacts exist. Exact refusal terminal52619e4f and CRC8 archive6fda8560 are retained; P7 native fact-time source proposal remains subject to review/tool controls/official Linux gates, original b9 GREEN remains bounded.\n'
if '## 2026-11-24: development Clock dependency route refused' in body:
    raise RuntimeError('Preserve existing ledger entry')
ledger.write_bytes((body+entry).encode('utf-8'))
print('Prepared measured terminal refusal and retained safeguards')
