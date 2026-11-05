from pathlib import Path
import subprocess,json
root=Path('C:/Users/NSDAA/CRYPTO');archive=root/'.cache/continuation-20261024/linux-archives/P5-FINANCIAL-SNAPSHOT-ARCH-9c7'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
files=sorted(p for p in manifest['files'] if p.startswith('tests/architecture/') and Path(p).name.startswith('test_') and p.endswith('.py'))
assert files and (archive/'source/tests/architecture').is_dir()
record={'head':manifest['head'],'wrapper_session':51492,'exit':1,'failure':'literal file-only wrapper rejected directory tests/architecture at path.is_file() before router invocation','native_invoked':False,'pytest_collected':False,'architecture_result':'UNQUALIFIED_NOT_RUN','source_changed':False,'only_next_selector_correction':files,'same_product_source_x86_session':93528}
(archive/'directory-selector-preflight-failure.json').write_bytes(json.dumps(record,indent=2).encode('utf-8'))
for tree in [root/'.claude/worktrees/financial-read-wait',root]:
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();result=' Architecturex8693528 running onfrozen9c7/ZIPfa8d; ARM51492 stopped PRE-ROUTER at wrapperfile-onlyselectorcheck for directorytests/architecture, no collection/nativeexecution or productfailure. Originalfailure saved directory-selector-preflight-failure.json; onlycorrection explicit'+str(len(files))+'literalarchitecturefiles, afteractualEnginechildARM7releasesrouter. No tests/guards/assertions/budget/policy changes; uncollectedARMscope onlynext.';hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 financial decode/read-wait composition'):lines[i]=line+result;hits+=1
  elif line.startswith('| P5 fresh anchored financial replay producer |'):
   c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+result;hits+=1
  elif tree==root and line.startswith('| Phase 5 full closure |'):
   c=line.split('|');c[2]=' ROOT01a187fc / win-naji; successorCodex p8-gemini; Claude85437152 independentread-onlyreview ';c[3]=' ACTIVE full5/6 priority. Actualcurrent outcomes/owners in individualNow rows; PR96wholeRED3c9ddd/nativefinancialsetupcauseUNKNOWN, focused1PASSonlynonrepro. Financialoriginal500+affected43PASS EACH; currentarchitecture/producerwholegates/dependencymerges/actualfiniteEngine+E17/SI9/E18/MVremaining/SI8/E19/H1-H5/V/mutations/release/requireddeploy/useracceptanceOPEN. No boundedcomponent/queuedPR claimedfullphase. ';lines[i]='|'.join(c)
 assert hits==3,(tree,hits)
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: preserve architecture selector preflight and exact uncollected scope'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
print(json.dumps({'file_selectors':files,'count':len(files),'native_test_was_not_run':True}))
