from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,subprocess
r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/root-profile-native31-codec'
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/profile-config-codec-remedy-v1'
base='490c8a7862cd609fb37ba5284936cb1bcebd016b';author='78ca314b7dd132216f29824f29e3ff320c4a9e54'
patch=q/'REMEDY_ONLY.patch';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(patch)=='d1740c34fc6795920ff442ddccb85b68d66e58bd286ede935175bc08a63b8589'
assert not w.exists();subprocess.run(['git','worktree','add','--detach',str(w),base],cwd=r,check=True,capture_output=True)
subprocess.run(['git','apply','--check',str(patch)],cwd=w,check=True)
subprocess.run(['git','apply',str(patch)],cwd=w,check=True)
files=['src/trader/sys/service/paper_configuration.py','src/trader/sys/service/paper_profiles.py','tests/unit/service/test_paper_profiles.py']
def git(*a):return subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
for f in files:
    raw=subprocess.check_output(['git','show',author+':'+f],cwd=r)
    assert (w/f).read_bytes().replace(b'\r\n',b'\n')==raw.replace(b'\r\n',b'\n'),f
old=ast.parse(subprocess.check_output(['git','show',base+':'+files[-1]],cwd=r,encoding='utf-8'))
new=ast.parse((w/files[-1]).read_text(encoding='utf-8'))
oldnodes={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
newnodes={n.name:ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
assert all(newnodes.get(k)==v for k,v in oldnodes.items())
assert len(set(newnodes)-set(oldnodes))==1
review={'utc':datetime.now(timezone.utc).isoformat(),'grade':'CLOSED_0_BLOCKING_FINDINGS_ISOLATED_SOURCE_ONLY','author':author,'baseline':base,'worktree':str(w),'patch_sha256':sha(patch),'exact_author_files':{f:sha(w/f) for f in files},'old_test_nodes_exact':len(oldnodes),'new_causal_tests':1,'review':['Original Registry adapter dump/parse typed value codec is preserved inside opaque canonical name/type envelope','Only new profile config identity sites changed; original financial float guards still reject, no str(float) or Domain codec changes','Native configuration current/comparison uses same deterministic helper; actual original Core load remains required','Prior original30 function/control/payload/wait nodes exact; financial WIP b951 source excluded from this isolated review copy'],'native':'All31 UNRUN after measured RED1/29UNRUN; currentPG then router after Recon22','phase_acceptance':False}
p=q/'ROOT_ISOLATED_REMEDY_SOURCE_REVIEW.json';assert not p.exists();p.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
h=w/'docs/HANDOFF.md';b=h.read_bytes();s=b.decode('utf-8');line='ANSWER '+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')+' TO E11/CLAUDE/ROOT: Rootisolated temporaryreviewcopy 490c+exactREMEDY_ONLY d174 source-onlyreview CLOSED0 '+sha(p)+'. Threeauthoredfilebytes exact78ca; alloldtestnodes exact/newcausal1. Native31UNRUN (actualprior1FAIL/29UNRUN preserved), currentPG and routerafterRecon22 next. Thiscopy excludesb951financialWIP and grantsno defaultfactory/phaseacceptance.';s=s.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line,1);assert h.read_bytes()==b;h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=w,check=True);subprocess.run(['git','add','--',*files,'docs/HANDOFF.md'],cwd=w,check=True);subprocess.run(['git','commit','-m','Qualify isolated native profile configuration codec remedy for target checks'],cwd=w,check=True)
head=git('rev-parse','HEAD');receipt=r/'.cache/integration/ROOT_PROFILE31_FROZEN_COPY.json';assert not receipt.exists();receipt.write_text(json.dumps({'head':head,'worktree':str(w),'author':author,'review_sha256':sha(p),'grade':'temporary exact source test copy'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'worktree':str(w),'review_sha256':sha(p)}))
