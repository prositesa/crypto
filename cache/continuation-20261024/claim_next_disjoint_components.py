from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
out=base/'next-disjoint-components-claims';out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
ports_path=base/'phase5-continuation/E1-ports-proposal/proposal.json'
server_path=base/'p6-si6a-server-next/proposal.json'
assert sha(ports_path)=='f08cd3dda3f5d31b48940a33afa07350cc5572f0b2c01db798726c895c4fb856'
assert sha(server_path)=='4cc9a60ef8cc652068245cf59e38466aaffcdfcf0538a351e232e37dbc63ea31'
ports=json.loads(ports_path.read_text(encoding='utf-8'));server=json.loads(server_path.read_text(encoding='utf-8'))
items=[('codex-p5-e1-vocabulary','codex/p5-e1-vocabulary','80fc5f149c4f70e44b3cfed9ddd6b9bc96a1786b',ports['minimal_claim_paths']),('kimi-p6-chatgpt','kimi/p6-chatgpt-provider','7b245735112faef21578f7b08ab9814a8e47ce89',server['smallest_immediate_claim']['new4_paths'])]
for folder,branch,head,paths in items:
 place=root/'.claude/worktrees'/folder
 assert git(place,'rev-parse','HEAD')==head and git(place,'branch','--show-current')==branch
 assert not git(place,'diff','--cached','--name-only')
 assert len(paths)==4 and all(not (place/name).exists() for name in paths)
assert git(root,'rev-parse','HEAD')=='9437f1df9f8f3d403bbf82550a610ec24c6da29a'
assert not git(root,'status','--porcelain=v1')
notes=[('''
- 2026-10-24, Codex01a16a93 ROOT / kr4_review / win-naji: SAME PR15 E1 models/ports4 CLAIM.
  Exact4NEW agentpaths src/trader_domain/{venue_models.py,venue_ports.py};
  tests/unit/execution/{test_venue_models.py,test_venue_ports.py}. DisjointfromMVoutcomes6paths
  andROOTGlossary. Reuse H5-01/ContractVenue/VenueId/InstrumentKey/guard_wire byidentity, no
  duplicatedFAPI/DAPIenum/signing/runtime/grant. Complete18reads/7token-firstwriteprotocols,
  frozenDecimal strictscopedmodels. VenueResult.exch_code is readonlystableEXCH reasonview of
  owner's writeoutcome, not another mutableclassifier; rawinteger stays outcome.exchange_code,
  separatelynamednative_code preserves nativeint|string withoutcoercion/contradiction. Do not
  import unfinishednewwrite subtype; requests/models first, finalresultbinding afterMVfreeze.
  ONLYVenueEvents/UserEvent member deferred toactualE3types; noAny/emptyProtocol/absentimport.
  ROOTdecision isroutine ABIimplementation of O8/AMD5, not a newuserdecision. Source after
  claimcommit+successfulsync. IDs94retained; formalE1/fullPhase5 acceptance stillOPEN.
''','| P5 E1 models and ports | win-naji; Codex01a16a93 ROOT / kr4_review; SAME PR15 | Exact4newpaths CLAIMED, disjointMV6. 18reads/7writes/models; nativeonlyafterfreeze. ActualE3UserEvent/events member deferred explicitly; no formalE1 acceptance. |'),('''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: SAME PR13 SI6A server/slots4 CLAIM.
  ExistingSI8actual149 closed; B5source7b2457351 frozen and only8changednative session72180
  RUNNING. Exact4NEW agentpaths src/trader_safebox/attestd/{server.py,slots.py};
  tests/safebox/attestd/{test_server.py,test_slots.py}. ROOTMANIFEST4FILErows; ROOTscope_sb.py
  andarchitecturetest_tripwires.py onlyexactjustifiedsocket findings, never pregrant generic
  network/process/time access. Actual AF_UNIX/SO_PEERCRED peerbinding and boundedframeadmission,
  native3host/1provider atomic lease/release; trustedbackend absence/UNKNOWNrelease refuses.
  Never release answer before trustedattestationack, no runner-suppliedhash/body authority.
  Trusteddeadline/episode/kind/rolecategory cannotbeinferredfromCallRun or PROBEpromotedtoFINAL.
  Keep8protocol/profileproduction+wire/peers/B5/B6 exact. Fakebackend/nativeUNIX tests are
  componentproof, not IMAGE/realvendor/attestation/authority acceptance. IMAGEhelper/SF1release/
  charter.get/attestreceiver/authorityledger/outputwatcher/adapter remainplannedactualwork.
  Sourceonlyafterclaimcommit+sync. ROOTGit/sharedfiles; no accounts/paidcalls/deploy.
''','| Phase6 SI6A server and slots | win-naji; Codex01a16a93 ROOT / handoff_audit; SAME PR13 | Exact4newpaths CLAIMED; ROOTmanifest/exactsocketcontrols separate. Realpeer/admission/3host1provider leases; fakebackend notproductionauthority. Source aftersync; IMAGE/custody/attest/ledger remainOPEN. |')]
heads={}
for idx,(folder,branch,head,paths) in enumerate(items):
 place=root/'.claude/worktrees'/folder
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8');marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 note,row=notes[idx];after=before.replace(marker,marker+note,1)
 anchor='| P5 E1 write outcomes/codes/OP4 |' if idx==0 else '| Phase6 B5 profile subset migration |'
 old=next(x for x in after.splitlines() if x.startswith(anchor));assert row.split('|')[1].strip() not in before
 after=after.replace(old,old+'\n'+row,1);assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim next disjoint '+('E1 models and ports' if idx==0 else 'SI6A server and slot admission')],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
p=root/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8');marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
after=before.replace(marker,marker+''.join(note for note,row in notes),1)
for note,row in notes:
 anchor='| P5 E1 write outcomes/codes/OP4 |' if 'P5 E1 models' in row else '| Phase6 B5 profile subset migration |'
 old=next(x for x in after.splitlines() if x.startswith(anchor));after=after.replace(old,old+'\n'+row,1)
assert p.read_text(encoding='utf-8')==before
p.write_text(after,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: coordinate disjoint E1 ports and attestd admission claims'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','claude/project-status-remaining-dd262f'],cwd=root,check=True)
heads['claude/project-status-remaining-dd262f']=git(root,'rev-parse','HEAD')
(out/'receipt.json').write_text(json.dumps({'heads':heads,'paths':{item[1]:item[3] for item in items},'release':'WAIT_SUCCESSFUL_SYNC','full_phase_acceptance':False},indent=2),encoding='utf-8',newline='\n')
print(json.dumps(heads),flush=True)
