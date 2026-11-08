from pathlib import Path
import datetime
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=R)
p=R/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE: Root actualPR159 DRAFT source d58fb5e26e4354897e99c60aeb771bc3b87f5742 pushes same E17consumer two-node SYSTEM connection. CurrentdefaultPG84786 TERMINAL GREEN159 STATIC/CLEAN/tool+plans/source unchanged; official ROOTSYS-TWO-d58fb onlynew2actor/emptyledger/denystartup cases RUNNING76558, oneisolatedDocker slot. Engine/OMS/Writer actual, alloriginaltestcodeinverse exact, no fakeauthority/JournalScan/READY. Native2 consumes real _start_execution but deliberatelycustomactorfactory; execution_inputs systemkw remainsSOURCEqualified, fullproductionfactory OPEN. UIDindependentintegratedreview running; originalrecordowner census alreadyrefuses missingactor beforephysicalSYSread, no fabricatedbypassclaim/newsourcepatch. Source156 currentab48 result nowqualified6 acrossf33actualcorrectedoffset2PASS+84negative/MAX4PASS, original6CRED2P1F retained; rowprimitiveDATAonly, actualSourceabsenceproducer stillOPEN andReconpreflightingit. PAPER104+affected10 reviewed/500positive retained; UIDfreshpreflight3985 proves missing genuinefinancial/profile/GENESIS consumer notguardbug. E11 derives exactexistingcapital/profile/funding issuers; existingUSD10000decision reused, no question/defaultfinancialinvention. Claude retains train8bARM→c7→2363 queue; Rootno routerjob/fullgate. LatestnormalRootsync LOCK_HELD, codepushed butcompleteignoredmirror unconfirmed/nooverride. Full5/6/defaultfactory/gates/review/verifiedmerge/deploy/finalacceptanceOPEN.\n'
lines=s.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('ANSWER ') and 'Root SAME E17 existingconsumer developmentdeps' in x);lines[idx]=note.rstrip()
updates={
 'P5 E17 restored execution inputs':'Root01a187fc successorUID6a517 / win-naji / PR159DRAFT | Actualsource d58f originalsamejournal+allsealedactualactor SYSTEM before any Source/VenueStart; onlytwo nodes/import/frozenoriginalmethods, originalONEshieldedstartupTask/currentowner rechecks. Wholemoduleinverse/alloldtestcode held, Ruff/format/mypy2GREEN/currentdefaultPG159STATIC GREEN CLEAN. Actualnew2 actororder/emptyledger/denyVenueStart RUNNING76558; customgenuineactorfactory, production execution_inputs kw SOURCEonly. UIDintegratedreview/cancel-swap-held/fullaffected/defaultfactory/ARM/fullphase OPEN.',
 'Native Source child sameFULL interval causal qualification':'Recon SAME156 / Root+UID/E11 review | Currentab48 bounded6 qualified acrossf33genuinecorrectedcutoffset2PASS+84exactCountcodec/SQLMAX4PASS; productf33/healthyAST/tool+plans held,6C actual2P1F oldoracle RED retained. Missingprimitivecaller/Source.publish_pass refusal means realabsenceproducer OPEN; Reconpreflights it now, no oldGREEN replay. Prior5/20/28/8 boundedpasses/reviews retained. Source/default/full159/ARM/phase OPEN.'
}
for key,value in updates.items():
 ids=[i for i,x in enumerate(lines) if x.startswith('| '+key+' |')];assert len(ids)==1,key;lines[ids[0]]='| '+key+' | '+value+' |'
s='\n'.join(lines)+'\n'
ap=R/'AGENTS.md';ab=ap.read_bytes();a=ab.decode('utf-8').replace('\r\n','\n');source=(W/'AGENTS.md').read_text(encoding='utf-8');pat=r'  \(64\).*?(?=\n  \(\d+\)|\n- Live coordination|\n## |\Z)';lesson=re.search(pat,source,re.S);assert lesson and '  (64)' not in a;idx=a.index('- Live coordination between assistants');a=a[:idx]+lesson.group(0).rstrip()+'\n'+a[idx:]
assert p.read_bytes()==before and ap.read_bytes()==ab
p.write_text(s,encoding='utf-8',newline='\n');ap.write_text(a,encoding='utf-8',newline='\n')
for args in [('diff','--check'),('add','--','docs/HANDOFF.md','AGENTS.md'),('commit','-m','docs: track actual SYSTEM consumer gate and qualified corrected-cut controls'),('push','origin','main')]:subprocess.run(['git',*args],cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R).decode().strip())
