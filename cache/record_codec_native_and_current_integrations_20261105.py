from pathlib import Path
import subprocess,json
root=Path('C:/Users/NSDAA/CRYPTO');codec=root/'.claude/worktrees/control-fallback-codec';archive=root/'.cache/continuation-20261024/linux-archives/P5-CODEC-ROW-WITNESS-9351';label='P5-CODEC-ROW-WITNESS-NEW1-ARM'
r=json.loads((archive/(label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after']
receipt=codec/'.cache/linux-gate'/label/'run-0001';summary=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert summary['router']['removed'] and summary['verdict']=='GREEN' and summary['steps']['pytest-B']['report']['outcomes']=={'passed':1}
out=root/'.cache/p5-control-codec-current1/row-damage-proposal-20261105/native-ARM-9351';out.mkdir(exist_ok=False)
for name in ['summary.json','router-pytest-B.log']:(out/name).write_bytes((receipt/name).read_bytes())
result='PR85 actual9351 FIRSTnewactualcanonicalrowdamage1PASS ARMca462fe5/source2037ZIP936bbcc2/sourceprepostheld/strictremovedtrue; canonicalreceipt native-ARM-9351. Newcase202a retainswholeoriginal82AST+production686150, actualpositiveencodedrow thenvalidpayload7→6 underUNCHANGEDhead/hash/link/end/padding, exactCHAINrefusal. Original767PASS EACH heldowninputs, no fresh768 claim; new1x86UNRUN whileUIDexclusive59205. AddedtestsourceindependentROOTCLOSED0; actualnativeintegratedreview/currentmainintegration/inheritedgenuineAdmin-Risk-Liveprereqs/CORE400/fullcurrentgate/finalhead/verifiedmerge OPEN. DRAFT/SIZE_HELD actualGHbeforewitness973 notcodec220-onlyreadiness; codecDATAonly/no I/Oauthority/wholephaseclaim.'
def update(target,main=False):
 p=target/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 E17 control fallback codec '):lines[i]='- **P5 E17 control fallback codec CURRENT (Rootp8 / win-naji; PR85DRAFT):** '+result;hits+=1
  elif line.startswith('| P5 E17 control fallback codec |'):
   c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
  if main:
   safety='ActualSAMEbranch ordinarymainmerge1bf13a4b/finaldocs0ccb5736 clean/pushed; conflictHANDOFFonly/all3stages preserved, no semantic sourcechanges. All8criticalpins exact1b408/frozen2060/native11PASS EACHa9ff/f378 remainownqualified; auditb2dd and currentintegratione810 prove no routine11/106/767/33replay. AFTERmodernmainintegration ALLtracked3084vs900e (old12367includedabsentmodernfixtures, notproposeddeletions): genuineSafety394+Kernel280+EJ201+Authority383+Control349+Lifecycle399+Custody393+Codec220+Admin460+coord5. SIZE_HELD/noDraftPR untilgenuineprerequisitesmain/currentinputqualification/sourcefinalsize. Newmain15pathoutcomes+contractfixtures+classificationtest+coord; grants/config/package/locks held. Next13literalarchitecture+classificationselectors afterRootslotdisposition, no fullphase/runtime/deploy acceptance.'
   if line.startswith('- **P5 owned safety current integration '):lines[i]='- **P5 owned safety current integration CURRENT (Rootp8 / authoruid_peer / win-naji):** '+safety
   elif line.startswith('| P5 E17 owned emergency/control lifetime |'):
    c=line.split('|');c[3]=' '+safety+' ';lines[i]='|'.join(c)
   elif line.startswith('- **P5 E11 execution configuration integration '):lines[i]=line+' SuccessorRoot delegates e11_integrated_review BEFOREordinarycurrentmainintegration intoSAMEPR95/d164existingbranch; exactownproductpins/retrytests held, preserveallconflictstages/currentfixtures, sourceconflicts STOPforRoot beforesemanticedit. No repeated2/4629/1386 withoutchangedinputs; currentactualscope+sourcequalification+gates next, no otherDockerjobs.'
   elif line.startswith('| P5 E11 execution configuration integration |'):
    c=line.split('|');c[2]=' Rootp8 / integratione11_integrated_review / win-naji; SAMEPR95 ';c[3]=c[3].rstrip()+' BEFOREintegrationclaim: mergecurrentmainonly/preserveoriginald164ownpins+allfixtures+conflictstages; no semanticconflictresolution/newtests whileUIDexclusive. ActualcurrentALLtracked/inputqualification/gates/merge pending. ';lines[i]='|'.join(c)
   elif line.startswith('- **P5 private-stream lifecycle revision '):lines[i]=line+' Independentactualsource/native97supplement274b0916 CLOSEDbounded0/current0885 onlyHandoffdelta, actual389ALLtrackedvsf985; x86/currentwholegate stillOPEN.'
   elif line.startswith('| P5 private-stream lifecycle revision |'):
    c=line.split('|');c[3]=c[3].rstrip()+' Actualnative/sourceintegratedsupplement274b0916 CLOSED0; actual389currentnot387, same97reusevaliddocsonlyhead. ';lines[i]='|'.join(c)
 assert hits==3;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record native row witness and exact current producer dependencies'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=target,check=True)
update(codec);update(root,True)
