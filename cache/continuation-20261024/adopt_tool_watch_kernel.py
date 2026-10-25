from pathlib import Path
import json,hashlib,subprocess,re
R=Path('C:/Users/NSDAA/CRYPTO');B=R/'.cache/continuation-20261024';T=R/'.claude/worktrees/kimi-p6-chatgpt';O=B/'p6-grok-tool-watch-kernel/root-adoption';O.mkdir(exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def g(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
release=json.loads((B/'p6-tool-watch-root-metadata-claim/source-release.json').read_text(encoding='utf-8'));assert release['claim_sha256']=='bdd9c4c6adb53a33c19aaa6acaef47e81f0808a357ee043581cf0de4d519fa29';ready=B/'p6-grok-tool-watch-kernel/proof/source-ready.json';assert sha(ready)=='96d8e0eb9b989095808dbde27ef8b55e6435939409c00c49e2de04850483a0b4';v=json.loads(ready.read_text(encoding='utf-8'));assert set(g(T,'status','--porcelain').splitlines())=={'?? src/trader_safebox/attestd/tool_watch.py','?? tests/safebox/attestd/test_tool_watch.py'}
for f in v['files']:assert sha(T/f['path'])==f['sha256']
scope=T/'tests/architecture/rules/scope_sb.py';before=scope.read_bytes();(O/'scope_sb.before.py').write_bytes(before);s=before.decode('utf-8');anchor=')\n"""The scope findings the SAFE BOX tasks own';assert s.count(anchor)==1;insert='''    Grant(
        "src/trader_safebox/attestd/tool_watch.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; brain-design AMD6/B13 tool observation",
        "Check and close only the borrowed connected IMAGE AF_UNIX control on refusal.",
    ),
''';scope.write_bytes(s.replace(anchor,insert+anchor,1).encode('utf-8'))
man=T/'src/trader_safebox/data/MANIFEST.toml';mb=man.read_bytes();(O/'MANIFEST.before.toml').write_bytes(mb);extra=''
for f in v['files']:extra+='\n[[file]]\npath = '+json.dumps(f['path'])+'\nkind = "FILE"\nsha256 = '+json.dumps(f['sha256'])+'\n'
man.write_bytes(mb+extra.encode('utf-8'));assert man.read_bytes().startswith(mb)
raw=(R/'docs/HANDOFF.md').read_bytes();s=raw.decode('utf-8');i=s.index('## Historical Now checkpoint before');cur,tail=s[:i],s[i:];pat=r'^- \*\*P6 nextactualprogramming CLAIMED:\*\*.*?(?=^- \*\*|^## |\Z)';new='''- **P6 tool observer kernel SOURCE ADOPTED, firstnativepending:** NEW2source96d8 exact
  tool_watch00c3814a/test4d7814f4; ROOTpublishedmetadataownershipbdd9/e7215. AddedONLYone
  scope_sb exactsocketimportrow forborrowedAF_UNIXcontrol plus2actualFILEmanifestrows;
  alloldmanifestprefix/grants/restrictedrows preserved. Source68plannedcases, actualcounts
  awaitfirstLinuxcomponentleg plusaffectedclosure/manifest/scopechecks. SAMEPR13finalbatch
  extensionlinux_final_review ongoing; no S09fixture/111closure orproductionbackendclaim.
''';cur,n=re.subn(pat,new,cur,count=1,flags=re.M|re.S);assert n==1;ls=cur.splitlines();ix=[j for j,x in enumerate(ls) if x.startswith('| Phase6 Grok tool observer and owned-pipe kernel |')];assert len(ix)==1;p=ls[ix[0]].split('|');p[3]=' SOURCEADOPTED96d8 NEW2exact/ROOTpublishedbdd9e7215; oneimportsocketgrant+2FILEmanifestrows. FirstLinuxNEWtest+affectedboundary/scopepending; samePR13batchreviewextensionactive. NoS09fixture/111closure or productionauth. ';ls[ix[0]]='|'.join(p);cur='\n'.join(ls)+'\n';(T/'docs/HANDOFF.md').write_bytes((cur+tail).encode('utf-8'))
paths=['src/trader_safebox/attestd/tool_watch.py','tests/safebox/attestd/test_tool_watch.py','tests/architecture/rules/scope_sb.py','src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'];subprocess.run(['git','add','--',*paths],cwd=T,check=True);subprocess.run(['git','diff','--check','--cached'],cwd=T,check=True);subprocess.run(['git','commit','-m','Add fail-closed Grok tool observation and owned-pipe control'],cwd=T,check=True);H=g(T,'rev-parse','HEAD');subprocess.run(['git','push','origin','kimi/p6-chatgpt-provider'],cwd=T,check=True);rec={'source':H,'author_ready':sha(ready),'metadata_claim':release,'files':{p:sha(T/p) for p in paths if p!='docs/HANDOFF.md'},'old_manifest_prefix_preserved':True,'old_grants_preserved':True,'native_executions':0,'review':'samePR13batchextensionactive','s09_closed':False};(O/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n',encoding='utf-8')
assert (R/'docs/HANDOFF.md').read_bytes()==raw;(R/'docs/HANDOFF.md').write_bytes((cur+tail).encode('utf-8'));mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=mem.read_text(encoding='utf-8');a=old.index('name: pr-workflow');mem.write_text('---\n\n## Current20261025: E0MERGED32df6; observerSOURCE'+H[:8]+' nativepending\n\n'+cur[cur.index('## Now '):cur.index('## Work board')]+old[a:],encoding='utf-8');subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Record coherent observer source and component verification next'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True);print(json.dumps({'source':H,'files':rec['files'],'receipt':sha(O/'receipt.json')}))
