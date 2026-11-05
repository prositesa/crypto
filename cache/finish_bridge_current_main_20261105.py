from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/project-status-remaining-dd262f';out=root/'.cache/p6-full-closure/p5-native-entry-admission-20261104/current-main-integration-20261105';out.mkdir(exist_ok=False)
def git(*args):return subprocess.check_output(['git',*args],cwd=tree)
assert git('diff','--name-only','--diff-filter=U')==b''
changed=git('diff','--cached','--name-only').decode().splitlines();expected=['docs/HANDOFF.md','docs/spec/readme-answers.md','src/trader/adapters/bybit/outcomes.py','src/trader/adapters/okx/outcomes.py','tests/unit/adapters/test_write_code_additions.py'];assert changed==expected,changed
ready=json.loads((root/'.cache/p6-full-closure/p5-native-entry-admission-20261104/SOURCE_READY.json').read_text(encoding='utf-8'))
for path,row in ready['files'].items():assert hashlib.sha256((tree/path).read_bytes()).hexdigest()==row['sha256'],path
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();result='CURRENTmain ordinaryintegration intoSAMEPR94 sourcebridge2pins c206/405a exactdaacc; mergeONLYcoordreadmepriority+Bybit/OKXoutcomes+theirnew50test, NOconfig/grant/package-manifest/plan changes. Oldactualnative12PASS EACH/source48360cd+targetreceipt retained OWNboundedinputs; downstreamgenuineEngine/Risk/Store defects nowrepairedinDEPENDENTPR101,currentnative1694PASS ARM/x86qualifiedoldscopes, no blanketbridge/fullphaseupgrade. PR94convertedDRAFT(autoMergewasnull); independentownbridgebatchreview/currentaffectedinputqualification/architecture/requiredfullgate/finalalltracked/expectedhead/verifiedmerge OPEN. Financialcallback/wholefiniteEngine/runtimeownership andlaterP5/P6 acceptance remainOPEN. No Dockerchecks whileRootexclusiveUID59205; code2/test237 unchanged.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 E17 actual native EntryAdmission bridge'):lines[i]='- **P5 E17 actual native EntryAdmission bridge CURRENT (Codex successor / win-naji; PR94DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 E17 actual EntryAdmission bridge |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
assert hits==3,hits
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'));subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','merge: qualify current main inputs for native entry admission bridge'],cwd=tree,check=True)
delta=git('diff','--name-only','daacc7eb17a1f6d583ad82b65bcd2a79fe3ad4ca','HEAD').decode().splitlines();assert delta==expected
head=git('rev-parse','HEAD').decode().strip();base=git('rev-parse','origin/main').decode().strip();num=git('diff','--numstat',base,'HEAD').decode();total=sum(int(v) for l in num.splitlines() for v in l.split('\t')[:2])
(out/'input-qualification.json').write_bytes(json.dumps({'head':head,'merged_main':git('rev-parse','HEAD^2').decode().strip(),'delta_from_original':delta,'own_source_test_pins_exact':True,'all_package_manifest_grants_config_plan_exact':True,'readme_change':'priority/review/continuation only; no bridge contract amendment','inherited_classifier_inputs':'enumerated; affectedarchitecture/consumerqualification beforewholegate','all_tracked_vs_current_main':total,'base':base,'gate_ready':False,'phase_closed':False},indent=2).encode('utf-8'))
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True);print(json.dumps({'head':head,'ALLtracked':total,'own_inputs_exact':True,'review_and_gates_pending':True}))
