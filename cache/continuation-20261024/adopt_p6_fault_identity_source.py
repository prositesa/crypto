from pathlib import Path
import subprocess,json,hashlib,tomllib,re
R=Path('C:/Users/NSDAA/CRYPTO');B=R/'.cache/continuation-20261024';T=R/'.claude/worktrees/kimi-p6-chatgpt';O=B/'p6-fault-identity-coherent-adoption';O.mkdir(exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def g(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
r1=B/'p6-call-fault-transport/proof/source-ready.json';r2=B/'provider-account-email-implementation/source-ready.json';assert sha(r1)=='a3593586c8f0abd03504e9a278faf30c745e9067a63df69f8c31c1d532d4a0d0';assert sha(r2)=='dddf9e9c1fcdb3e5119974fab90c856684eb9b510747b59cd861e5b09a0c193a';v1=json.loads(r1.read_bytes());v2=json.loads(r2.read_bytes());pins={v['path']:v['sha256'] for v in v1['files']};pins.update({p:v['sha256'] for p,v in v2['source'].items()});assert len(pins)==6 and all(sha(T/p)==h for p,h in pins.items());assert set(g(T,'diff','--name-only').splitlines())=={'src/trader_safebox/attestd/protocol.py','src/trader_safebox/attestd/server.py'};assert set(g(T,'ls-files','--others','--exclude-standard').splitlines())==set(pins)-{'src/trader_safebox/attestd/protocol.py','src/trader_safebox/attestd/server.py'}
manifest=T/'src/trader_safebox/data/MANIFEST.toml';old=manifest.read_bytes();(O/'MANIFEST.before.toml').write_bytes(old);before=tomllib.loads(old.decode('utf-8'));text=old.decode('utf-8')
for p in ['src/trader_safebox/attestd/protocol.py','src/trader_safebox/attestd/server.py']:
 row=[v for v in before['file'] if v['path']==p];assert len(row)==1 and row[0]['kind']=='FILE';anchor='path = '+json.dumps(p)+'\nkind = "FILE"\nsha256 = '+json.dumps(row[0]['sha256']);assert text.count(anchor)==1;text=text.replace(anchor,'path = '+json.dumps(p)+'\nkind = "FILE"\nsha256 = '+json.dumps(pins[p]),1)
for p in ['src/trader_safebox/attestd/call_fault_execution.py','tests/safebox/attestd/test_call_fault.py']:text+='\n[[file]]\npath = '+json.dumps(p)+'\nkind = "FILE"\nsha256 = '+json.dumps(pins[p])+'\n'
manifest.write_bytes(text.encode('utf-8'));after=tomllib.loads(text);assert len(after['file'])==len(before['file'])+2;assert all(a==b or a['path'] in {'src/trader_safebox/attestd/protocol.py','src/trader_safebox/attestd/server.py'} and {k:v for k,v in a.items() if k!='sha256'}=={k:v for k,v in b.items() if k!='sha256'} for a,b in zip(before['file'],after['file']))
scope=T/'tests/architecture/rules/scope_sb.py';sb=scope.read_bytes();assert sha(scope)=='a093c71c63c332888463714bca54cb7c05381bfd45927d0dd50457e61ee96cd1';(O/'scope_sb.before.py').write_bytes(sb);s=sb.decode('utf-8');anchor=')\n"""The scope findings the SAFE BOX tasks own';assert s.count(anchor)==1;addition='''    Grant(
        "src/trader_safebox/attestd/call_fault_execution.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; brain-design AMD6/B13 negative tool fault",
        "Validate only the transferred session's existing IMAGE AF_UNIX control socket.",
    ),
''';scope.write_bytes(s.replace(anchor,addition+anchor,1).encode('utf-8'))
raw=(R/'docs/HANDOFF.md').read_bytes();s=raw.decode('utf-8');i=s.index('## Historical Now checkpoint before');cur,tail=s[:i],s[i:];entry='''- **P6 NEW6 coherentSOURCE ADOPTED / nativepending:** fault4ready a3593586 +identity2ready
  dddf9e9c, SAMEindependentbatchextensione2b89de8 sourceCLOSED0; old59e2/1153 preserved.
  ROOTmanifest2existingFILEsha refreshed+2newFILErows, allotherrowbytes/kinds unchanged;
  oneexactscope_sb adapterimportsocketrow only; oldgrants/restrictedrows/kernel2 unchanged.
  Closedfaultv1 bindsactualsame-call/session/profile and waitsactualownerTaskcleanup before
  reply/slotrelease, submit0; codecdataaloneisnotobservedevent. Identitypureprivateprojection,
  noSMTPsender/recipient orPIIinlogs/repr. Native53plannedfault+newidentity+changedboundary/scope
  checks pendingactualsourcearchive. AcceptedE0/PR10dependencymerge nextbeforefinalfreeze;
  no knownREDS09wholegatereplay/old88or65blindrerun. Factory/UID1120client/S09/B6/B7/B11/fullP6OPEN.
''';a=cur.index('- **Workflow / NEXT:**');cur=cur[:a]+entry+cur[a:];ls=cur.splitlines()
for j,x in enumerate(ls):
 if x.startswith('| Phase6 bound negative CallFault transport |'):
  v=x.split('|');v[3]=' SOURCEADOPTEDa3594files+ROOTmanifest2updated2newFILE/oneexactNETimportgrant; independentNEW6reviewe2b89CLOSED0source. PlannedNEWfault53native+boundaries pending; productionfactory/UID1120client/S09OPEN. ';ls[j]='|'.join(v)
 if x.startswith('| Portal linked-account email projection |'):
  v=x.split('|');v[3]=' SOURCEADOPTEDdddfNEW2pureidentity8a019/testd547; sourcepeerNEW6e2b89CLOSED0. AuthStatus/wirev1unchanged/privacy/noI/O; newnativepending. DisplayloginemailonlynotSMTP; actualB6/B7/B11producerconsumerOPEN. ';ls[j]='|'.join(v)
cur='\n'.join(ls)+'\n';(T/'docs/HANDOFF.md').write_bytes((cur+tail).encode('utf-8'));paths=[*pins,'src/trader_safebox/data/MANIFEST.toml','tests/architecture/rules/scope_sb.py','docs/HANDOFF.md'];subprocess.run(['git','add','--',*paths],cwd=T,check=True);subprocess.run(['git','diff','--check','--cached'],cwd=T,check=True);subprocess.run(['git','commit','-m','Integrate bound tool refusals and private account identity metadata'],cwd=T,check=True);H=g(T,'rev-parse','HEAD');assert not g(T,'status','--porcelain');subprocess.run(['git','push','origin','kimi/p6-chatgpt-provider'],cwd=T,check=True);rec={'source':H,'files':{p:sha(T/p) for p in paths if p!='docs/HANDOFF.md'},'source_review':'e2b89de8eb9ad27457b928b866c320de864d7a29eaef1309d163975f40cd3e50','manifest_changed':'2existingFILEsha+2newFILEonly','scope_changed':'oneexactimports socketrow; restrictedrowsunchanged','native_executions':0,'next':'acceptedE0mainmerge/frozenfirstnewcomponenttests'};(O/'receipt.json').write_bytes((json.dumps(rec,indent=2)+'\n').encode('utf-8'));assert (R/'docs/HANDOFF.md').read_bytes()==raw;(R/'docs/HANDOFF.md').write_bytes((cur+tail).encode('utf-8'));subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Record coherent phase6 refusal and account identity source'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True);print(json.dumps(rec),flush=True)
