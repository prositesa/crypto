from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); gh='C:/Program Files/GitHub CLI/gh.exe'
gate=root/'.cache/gate-timeouts-pr-body-20261105.txt'
gate.write_bytes(('Adds AM5 read/write gate budgets (6000ms each, HUMAN-only) and fresh per-call deadlines from the same configured Clock. Invalid budgets and clock rollback refuse. Deadlines use exact Python integer nanoseconds under the existing Clock contract.\n\nActual source f570718c passed 20 focused checks on both x86 Linux and native router ARM; source/archive identities held before and after. Scoped Ruff/format and strict mypy passed; independent source review closed with no findings. Actual generated defaults add only the two gate keys and preserve all previous values. Full authoritative gates, real Bybit runtime binding and verified merge remain pending. Draft; no whole-phase acceptance.\n').encode('utf-8'))
subprocess.run([gh,'pr','edit','98','--repo','prositesa/crypto','--body-file',str(gate)],check=True)
tree=root/'.claude/worktrees/fresh-replay-validation'
p=tree/'docs/HANDOFF.md'; t=p.read_text(encoding='utf-8'); lines=t.splitlines()
result=' Actualb863 remedy6PASS EACH x86b334869d/ARMfc13c782 aftercausal4FAIL2PASS; review76eb5597 CLOSED0. Original13+fixed2 remain distinct validcontrols, no fresh19/fullgate claim. Broader affected risk/context/architecture checks running77751 on SAME frozenb863; fullcurrentgate/dependencyqualification/merge OPEN. Composed93709 original500 target stillRED11P1F/b79; snapshot-owner repair separate dependentgoal, no timing/budget change.'
for i,line in enumerate(lines):
 if line.startswith('- **P5 financial decode performance diagnosis'): lines[i]=line+result
 elif line.startswith('| P5 fresh anchored financial replay producer |'):
  c=line.split('|'); c[3]=' '+result.strip()+' '; lines[i]='|'.join(c)
 elif line.startswith('- ROOT current2026-11-05:'): lines[i]=line+result
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','commit','-m','docs: record anchored replay causal remedy and remaining full gate'],cwd=tree,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
body=root/'.cache/fresh-replay-pr-body-20261105.txt'
body.write_bytes(('Reuses a freshly reconstructed, fully anchored context/result within each pure replay or derivation call, preserving all original validation, financial arithmetic and public replay reconstruction. Public checked-stage calls are class-qualified so a hostile subclass cannot bypass external release/record anchors. No cross-call cache or timeout changes.\n\nThe actual hostile-subclass baseline failed four cases on each platform; the remedy plus two affected normal controls passed all six on x86 Linux and native router ARM with source/archive identity held. Earlier distinct semantic controls and original failures are retained. Independent source review is closed. Broader affected checks are running; current full authoritative gates and verified merge remain pending. The separate composed 500ms financial-read target remains RED on ARM and is not claimed solved by this producer. Draft.\n').encode('utf-8'))
subprocess.run([gh,'pr','create','--repo','prositesa/crypto','--base','main','--head','codex/p5-fresh-replay-validation','--draft','--title','risk: reuse fresh anchored replay derivation without virtual bypass','--body-file',str(body)],check=True)
