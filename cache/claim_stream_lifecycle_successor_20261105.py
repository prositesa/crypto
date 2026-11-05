from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines()
claim='SuccessorRootp8 delegated uid_peer_causal_repair BEFOREcacheedits, SAMEexistingLifecyclegoal/Rootclaim. LeaseONLY src/trader/adapters/base/sbox_verbs.py HubSubscription enqueue/dequeue native lifecycle revision, base/user_stream.py originalrevision throughbuffer/accepted delivery, ONEnewfocusedlifecycle testmodule. ActualP5a370/MVcurrenthash+amendments+ownership mustbe recheckedbeforeproposal. ReusecurrentHub/Relay primitives andexistingcachework, no designrewrite. Privatecontinuity token observesqueuedGAP/reconnect/close/overflow DURINGasyncawait; ordinaryevents mustretainorder/dedupe/EventStamp/wire andmustnotstarveeveryhighrateevent unnecessarily. No staleeventrelabelling/newauthority/caller-favourableproof, no publicHubItem/UserEvent schema/protocol/grants/default/timeout changes. Thisproducer is prerequisite for genuinefreshBybitWSruntime, NOTfullB2closure/UNKNOWNshortcut. CACHE-ONLY proposal/hoststatic; no trackededit/newbranch/nativeDocker/router untilRootadoption. Wholeactualsource/tests/coord<=400orHELD, no minify/droppedassertions/arbitrarysplits. Rootreserve exclusiveDockerfullUID59205 undercontrolledresourcehypothesis; NOotherDockerchecks/fullgates whileit runs, useexisting.venv lint/static. RootactoroldARM20releasedafter1694pass; no competingnativecalls untilRootassignment. Integratedreview/causalcurrenttests/currentdeps/gates/merge/full5/6 OPEN.'
hits=0;hasrow=False
for i,line in enumerate(lines):
 if line.startswith('- **P5 private-stream lifecycle revision CLAIM'):lines[i]=line+' '+claim;hits+=1
 elif line.startswith('| P5 private-stream lifecycle revision |'):
  c=line.split('|');c[2]=' Rootp8 / authoruid_peer_causal_repair / win-naji ';c[3]=claim;lines[i]='|'.join(c);hasrow=True
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' SAMEprivate-stream lifecycle cache-onlyproducer successorclaimedbeforeedits forB2positiveWS; no native/authority/scopeexpansion. UIDexclusivefull59205 nowrunning exactD4b/nootherDockerjobsatstart afterlocalprefix5nonrepro; resourcehypothesisnotcauseclaim/oldREDpreserved.';hits+=1
assert hits==2
if not hasrow:
 i=next(i for i,l in enumerate(lines) if l.startswith('| P5 Bybit positive WS margin composition |'));lines.insert(i,'| P5 private-stream lifecycle revision | Rootp8 / authoruid_peer_causal_repair / win-naji | '+claim+' |')
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'));subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True);subprocess.run(['git','commit','-m','docs: continue claimed stream lifecycle producer before positive WS composition'],cwd=root,check=True);subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True))
