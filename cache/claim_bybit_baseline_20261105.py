from pathlib import Path
import json,subprocess,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');packet=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104'
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
for name,row in ready['files'].items():
 if row['before_sha256']=='ABSENT':assert not (root/name).exists()
 else:assert hashlib.sha256((root/name).read_bytes()).hexdigest()==row['before_sha256'],name
 assert hashlib.sha256((packet/'files'/name).read_bytes()).hexdigest()==row['sha256'],name
result='SuccessorRootp8-gemini continues SAME claimedB2 firstproducer231, actualsource/preflightCAS matchesmainf433 andcurrentmain productunchanged. Sourcecriticalreviewd956ea55 CLOSED0 bounded. Officialaccount/RESTposition/WSposition/acct-mode contracts rechecked2026-11-05: deprecatedmode/balancefields andactualaccountmargin facts confirmed; no API/model/account call. BEFOREtrackedtest/sourceadoption claim codex/p5-bybit-margin-facts tempWTbybit-margin-facts, baselineONLYwholeNEW152test bytes/source3 unchanged, run23 existingAPIselectors BEFOREproducer remedy; newAPI1 onlyafterrealproducer. Exactsource3key_reads/recon_reads/user_stream andnewtest leased, Claudeoutcomes/fakes/oldtests untouched. Firstgoal actualSignedReads/accountmode+conservativeWSUNKNOWN/None only; no fullB2claim. Account→positions observations NOTatomic; mode/page/WSepoch/staleevent/currentruntimebudget andgenuineisolatedwallet facts remain requiredfollowup, no initialmargin-as-wallet invention. Goal<=400ALLtracked inclcoord orHELD; actualnative/source/review/gates/currentdeps/merge beforeclosure.'
p=root/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 Bybit position margin correctness B2 CLAIM'):lines[i]=line+' '+result;hits+=1
 elif line.startswith('| P5 Bybit position margin correctness B2 |'):
  c=line.split('|');c[2]=' Codex successor p8-gemini / win-naji; codex/p5-bybit-margin-facts ';c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):
  lines[i]=line+' Latest: EngineStore84245 now7PASS x86d28b/ARMpending; combinedarchitecture1386PASS x867e20/native22728pending. UIDpassiveexactA95cbbd 1PASS+emptycontext NONREPRODUCTION_ONLY/causeUNKNOWN (priorb084waslegB). SAMEB2 firstproducer baseline23claimedbeforetrackedchanges; no fullphaseclaim.';hits+=1
 elif line.startswith('- **P5/P6 native UID peer fixture initial-close repair'):
  lines[i]=line+' PassiveexactfailedLEG A overlayV2 sourcebase2046exact+oneignoredobserver/no port/assert/budgetchange, source-review56808ada CLOSED0, actual1PASS/log95cbbd6b/UNQUALIFIED-SUPPRESSED-CONTEXT[] andsourceheld. No exception observed/cause stillUNKNOWN; priorb084matching-sourcelegB alsoNONREPRODUCTIONONLY, notmatchingfailedlegA. No wholeREDupgrade; diskspace/currentresourceobservations nothistoricalcausalproof.'
 elif line.startswith('| Native UID fixture initial peer close |'):
  c=line.split('|');c[3]=c[3].rstrip()+' PassiveLEG A V2 exactfailed1PASS95cbbd/context[] UNQUALIFIED/nonrepro/causeUNKNOWN; oldb084legBnotmatchingfailedleg. WholeRED3c9ddd unchanged. ';lines[i]='|'.join(c)
 elif line.startswith('- **P5 actual prepared-entry integration causal repair'):lines[i]=line+' ExactStoreconsumer55f601 afterboth6P1F adopted84245, whole229test71efunchanged/standalone335 vsdaacc. Criticalsourceb49CLOSED0, actualnew7x86PASSd28b/sourceheld; ARMpending/rootARCHslot. Finitehistory/runtime/wholegate/main stillOPEN.'
 elif line.startswith('| P5 actual prepared-entry integration repair |'):
  c=line.split('|');c[3]=c[3].rstrip()+' ActualStore84245 afteroldboth6P1F now7PASSx86d28b; test229unchanged/sourceheld, ARMpending. Standalone335/fullstackSIZE_HELD/gates/finiteowner/mainOPEN. ';lines[i]='|'.join(c)
assert hits==3,hits
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True);subprocess.run(['git','commit','-m','docs: continue claimed Bybit causal baseline and record actual native progress'],cwd=root,check=True);subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True))
