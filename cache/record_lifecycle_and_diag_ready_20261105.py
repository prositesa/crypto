from pathlib import Path
import subprocess,json,hashlib,ast
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024/linux-archives';orig=base/'P5-GATE-TIMEOUT-CURRENT-11923';overlay=base/'P5-GATE-TIMEOUT-LEG-B-CONTEXT-DIAGNOSTIC-V2';runner=root/'.cache/continuation-20261024/run_gate_timeout_context_diag_leg_b_v2.py'
assert hashlib.sha256(runner.read_bytes()).hexdigest()=='b9dfe399072492a8bd5c26336c3734127427cdc543ae55835f240adcd120262d'
tree=ast.parse(runner.read_text(encoding='utf-8'));old=json.loads((orig/'manifest.json').read_text(encoding='utf-8'));new=json.loads((overlay/'manifest.json').read_text(encoding='utf-8'))
assert len(old['files'])==2048 and len(new['files'])==2049
assert all(new['files'][n]==sha for n,sha in old['files'].items())
assert set(new['files'])-set(old['files'])=={'scripts/uid_failure_context_diag.py'}
assert all(hashlib.sha256((overlay/'source'/n).read_bytes()).hexdigest()==sha for n,sha in new['files'].items())
assert hashlib.sha256((overlay/'source.zip').read_bytes()).hexdigest()=='80fcbf430a7fbaddc365768b7b3b63075f57988f41f5f880339c525f07db6f14'
expected=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='EXPECTED' for t in n.targets));assert len(expected)==3
for selector in expected:
 name,fn=selector.split('::');module=ast.parse((overlay/'source'/name).read_text(encoding='utf-8'));assert any(isinstance(n,ast.FunctionDef) and n.name==fn for n in module.body)
review={'reviewer':'ROOT independent of e11 author','status':'CLOSED bounded diagnostic preparation ZERO findings; UNRUN','runner_sha256':hashlib.sha256(runner.read_bytes()).hexdigest(),'original2048_pins_exact':True,'overlay_only':'unchanged previously reviewed passive V2 observer','guard':'exact archive/manifest/zip + exact ordered3 original failed LEG B selectors; AST/reserved preflight; source/archive/manifest pre/post','semantics':'no pytest/report/Writer/journal/timeout/payload/assertion changes; default report follows hookwrapper','classification':'original whole RED unchanged, zero is NONREPRODUCTION_CONTEXT_UNKNOWN, captured exception type is not causal fix; identity failure nonzero','docker_exclusive':'59205 active; no execution authorized concurrently','phase_accepted':False}
(overlay/'ROOT-INDEPENDENT-PREPARED-REVIEW.json').write_bytes(json.dumps(review,indent=2).encode('utf-8'))
result='PR103DRAFT actualf9c92/source683cc exactreviewedsource2+WHOLE271test; source381+HANDOFF6=387ALLtracked dated43c8, frozen2046ZIPc91da7c8. Review3a1e9926 CLOSED bounded0/currentCAS/plans/old3AST held/staticGREEN. NativeUNRUN (new9+all3venueolduserstream files pending), commonprivatecontinuity only/tokencaptureBEFOREawait/no wire/grant/default/authority change. No unusedBybitfactory/positivewallet/6000Clock/runtime/fullB2/full5/6 claim. ActualBybitruntime/openers/SIpeeraccountbinding prerequisite absent fromcurrentproduction_ports; cachepreflight3fe0a059 preserved, genuinepublishedproducer search active. Currentgates/dependencyqualification/finalsize/integratedreview/verifiedmerge OPEN; no otherDockerchecks whileUID59205.'
p=root/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines();out=[];hits=0
for line in lines:
 if line.startswith('| P5 private-stream lifecycle revisions |'):continue
 if line.startswith('- **P5 private-stream lifecycle revision '):line='- **P5 private-stream lifecycle revision CURRENT (Codex successor / win-naji; PR103DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 private-stream lifecycle revision |'):
  cols=line.split('|');cols[3]=' '+result+' ';line='|'.join(cols);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):
  line=line+' '+result+' PR98exactfailed3LEG-B passiveV2 diagnosticoverlay80fcb/runnerb9dfe RootindependentreviewCLOSED0/PREPARED-UNRUN, originalfullRED/causeUNKNOWN; no execution whileexclusiveUID59205.';hits+=1
 out.append(line)
assert hits==3,hits;assert p.read_bytes()==original
p.write_bytes(('\n'.join(out)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: track actual stream lifetime draft and guarded diagnostic readiness'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)
print(json.dumps(review))
