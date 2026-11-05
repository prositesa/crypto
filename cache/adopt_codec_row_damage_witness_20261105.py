from pathlib import Path
import subprocess,json,hashlib,ast
root=Path('C:/Users/NSDAA/CRYPTO');packet=root/'.cache/p5-control-codec-current1/row-damage-proposal-20261105';relative='tests/unit/service/test_control_fallback_codec.py';original=(packet/'original'/relative).read_bytes();candidate=(packet/'candidate'/relative).read_bytes()
assert hashlib.sha256(candidate).hexdigest()=='202a1a92a2f1687394faa830c065126122b6ea19b442e3d7c3d7173bbebe3448'
assert candidate.startswith(original);before=ast.parse(original.decode('utf-8'));after=ast.parse(candidate.decode('utf-8'));assert [ast.dump(n,include_attributes=False) for n in after.body[:len(before.body)]]==[ast.dump(n,include_attributes=False) for n in before.body]
assert len(after.body)==len(before.body)+1;assert after.body[-1].name=='test_canonical_row_payload_damage_is_refused_under_unchanged_native_head'
review={'reviewer':'ROOT independent of e11 author','status':'CLOSED bounded added-test source review ZERO findings; nativeUNRUN','candidate_sha256':hashlib.sha256(candidate).hexdigest(),'original_module_AST_exact':True,'contract':'positive original genuineencoded row; mutate canonical actualpayload7to6 validDATA samewidth, preserve originalanchor/hash/link/seq/end/padding; exactCHAINerror forces row-integrity guard not head-shape refusal','production_edited':False,'claims':'codecDATA only; no nativefilesystem/UID/admission/authority/runtime/fullphase','PRscope':'actualGitHub973 lines beforewitness, inheritedadmin/status goals notaccepted; branch SIZE_HELD untilgenuineprereqs/currentintegration','native':'only NEW1 pending; prior767each notrerun absentchangedinputs'}
(packet/'ROOT-INDEPENDENT-ADDED-TEST-REVIEW.json').write_bytes(json.dumps(review,indent=2).encode('utf-8'))
tree=root/'.claude/worktrees/control-fallback-codec';assert not tree.exists()
subprocess.run(['git','worktree','add',str(tree),'codex/p5-control-fallback-codec'],cwd=root,check=True)
def git(*args):return subprocess.check_output(['git',*args],cwd=tree)
assert git('rev-parse','HEAD').decode().strip()=='8c6bb70d3732f03f01268e4e22d60119fc4fca6d';assert git('status','--porcelain')==b'';assert (tree/relative).read_bytes()==original
production='src/trader/sys/service/control_fallback_codec.py';assert hashlib.sha256((tree/production).read_bytes()).hexdigest()=='6861501a2e1995a7b97347215ff3b196b9af1148f0ac11a8cdf480eaa42760bb'
# Current branch is already claimed for this exact test by root before cache authoring.
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();result='SamePR85@8c6bb ClaudeMAJORactualrowwitness gap: BEFOREsourceadoption Root successor owns ONLYwholecodec testappend, production686150 unchanged. Originalmodule82/AST/assertions/767PASS EACH retained. New18line actualcanonicalpayloaddamage case202a independentlyROOTreviewCLOSED0, staticGREEN; NATIVEUNRUN/new1 only next. ActualGitHubscope973beforewitness includesgenuineinheritedAdmin/Risk/Live goals, SIZE_HELD untilgenuineprerequisite/currentmainintegration; no fabricated221ready/phaseclosure. NO Dockerchecks untilUIDexclusive59205 ends, routercurrently50404reserved. Source/gates/currentinputs/finalsize/batchreview/verifiedmerge/runtime/full5/6 OPEN.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 E17 control fallback codec '):lines[i]='- **P5 E17 control fallback codec CURRENT (Rootp8 / win-naji; PR85DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 E17 control fallback codec |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
if not any(l.startswith('- ROOT current2026-11-05:') for l in lines):
 i=next(i for i,l in enumerate(lines) if l.startswith('## ملخص'));lines.insert(i+2,'- ROOT current2026-11-05: '+result);hits+=1
assert hits==3,hits
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: claim actual codec row witness before source adoption'],cwd=tree,check=True)
(tree/relative).write_bytes(candidate)
subprocess.run(['git','add',relative],cwd=tree,check=True);subprocess.run(['git','commit','-m','test(p5): reject actual serialized control row payload damage'],cwd=tree,check=True)
head=git('rev-parse','HEAD').decode().strip();assert git('diff','--name-only','8c6bb70d3732f03f01268e4e22d60119fc4fca6d',head).decode().splitlines()==['docs/HANDOFF.md',relative]
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
(packet/'ROOT-ADOPTION.json').write_bytes(json.dumps({'head':head,'source':head,'tree':str(tree),'production686150_exact':True,'original82_AST_exact':True,'new_test18':True,'native':'UNRUN','PR_scope':'SIZE_HELD inheritedprerequisites; no autoqueue'},indent=2).encode('utf-8'));print(json.dumps({'head':head,'native':'UNRUN','scope':'HELD'}))
