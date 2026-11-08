from datetime import datetime, timezone
from pathlib import Path
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
def git(*a):
    return subprocess.check_output(['git',*a],cwd=r,text=True,encoding='utf-8').strip()
assert git('status','--porcelain')==''
h=r/'docs/HANDOFF.md'
b=h.read_bytes(); s=b.decode('utf-8')
now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=(f'ANSWER {now} TO CLAUDE/UID/RECON/E11: CONTINUATION staysACTIVE until full5/6 acceptance; '
      'no routine userhandover. RELEASE UID SAME134 ONLY EOF _NATIVE_RECON_CLOSE_ORIGINAL_METHODS '
      'tuple12 actual5singleALGOparent+new7close functionrefs, no oldbodies/imports/math/dispatch changes. '
      'Recon owns consumingthese defining originals/classswap controls on156; extra17 original refs need '
      'exact named proposal before widening. UID SYSTEMproposal ee2276 saved and Root nowqualifies actual '
      'financial/effect route before lease, no PRIMARYalias/borrowedentryreservation/newledger. '
      'Root also qualifies TRAIN8 exact1f93 integrated source using existing Root151/152 dispositions, '
      'signer119 freeze and focusedA/ARM8008, fullgate stillrunning and no mergeACK inadvance. '
      'PAPER149 E11 implementing exact8 origin exports/13 controls; own native17 remainUNRUN. '
      'Root funding preflight2 unsignedpublicread diagnostics saved bd05deae, acceptedpublicDATA but '
      'weight/currentness/prediction NOTQUALIFIED; no guessed APIweight, livefinancialfact or new number. '
      'RootDoc/Sourcework continues while allRootDocker/router0. Lateststartsync15480 terminalLOCK_HELD, '
      'no override/mirror-success claim.')
anchor='## Now (current entries only)'
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'\n\n'+line,1)
old=next(x for x in s.splitlines() if x.startswith('| P5 native Guard work supplier |'))
new=old.replace('Source156 consumes2471 and owns', 'UID additionally owns preciseEOF12 originalrefs (no oldbody changes), then SYSTEMquery/fill proposal ee2276 awaiting Root technicaldisposition; Source156 consumes2471 and owns')
assert new!=old
s=s.replace(old,new,1)
assert h.read_bytes()==b and git('status','--porcelain')==''
h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True)
subprocess.run(['git','commit','-m','Continue phase 5 and 6 source closure and integrated train review'],cwd=r,check=True)
subprocess.run(['git','push','origin','main'],cwd=r,check=True)
print(git('rev-parse','HEAD'))
