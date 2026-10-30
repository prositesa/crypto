from pathlib import Path
import ast, collections, hashlib, json, re, subprocess, tomllib
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/published-si5-integration-20261030'; e.mkdir(exist_ok=True)
expected='060b76312c753991d06cbca19ee7ff7ce72e8f2e'
assert subprocess.check_output(['git','rev-parse','MERGE_HEAD'],cwd=repo,encoding='utf-8').strip()==expected
paths=['src/trader_safebox/data/MANIFEST.toml','tests/architecture/rules/scope_sb.py','tests/architecture/test_tripwires.py']
stages={}
for p in paths:
 stages[p]={n:subprocess.check_output(['git','show',f':{n}:{p}'],cwd=repo) for n in (1,2,3)}
 for n,raw in stages[p].items(): (e/(p.replace('/','_')+f'.stage{n}')).write_bytes(raw)
 raw=(repo/p).read_text(encoding='utf-8'); chunks=[]; pos=0; index=0
 pattern=re.compile(r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]+\n',re.M|re.S)
 for m in pattern.finditer(raw):
  chunks.append(raw[pos:m.start()]); a,b=m.group(1,2)
  if p.endswith('MANIFEST.toml'): middle='\n[[file]]\n'
  elif p.endswith('scope_sb.py') and index==0: middle='    ),\n    Grant(\n'
  else: middle=''
  chunks.append(a+middle+b); pos=m.end(); index+=1
 chunks.append(raw[pos:]); text=''.join(chunks); assert index==(2 if p.endswith('scope_sb.py') else 1)
 assert not any(x in text for x in ('<<<<<<<','=======','>>>>>>>'))
 (repo/p).write_text(text,encoding='utf-8',newline='\n')
 if p.endswith('.py'): ast.parse(text)
mfpath=paths[0]; ours=tomllib.loads(stages[mfpath][2].decode('utf-8')); theirs=tomllib.loads(stages[mfpath][3].decode('utf-8')); merged=tomllib.loads((repo/mfpath).read_text(encoding='utf-8'))
assert len({r['path'] for r in merged['file']})==len(merged['file'])
known={json.dumps(r,sort_keys=True) for doc in (ours,theirs) for r in doc['file']}
assert all(json.dumps(r,sort_keys=True) in known for r in merged['file'])
assert {r['path'] for r in merged['file']}=={r['path'] for doc in (ours,theirs) for r in doc['file']}
assert {k:v for k,v in merged.items() if k!='file'}=={k:v for k,v in ours.items() if k!='file'}=={k:v for k,v in theirs.items() if k!='file'}
bad=[r['path'] for r in merged['file'] if hashlib.sha256((repo/r['path']).read_bytes()).hexdigest()!=r['sha256']]
assert not bad,bad
def grants(raw):
 tree=ast.parse(raw.decode('utf-8')); return [ast.dump(n,include_attributes=False) for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='Grant']
scope=paths[1]; a=grants(stages[scope][2]); b=grants(stages[scope][3]); c=grants((repo/scope).read_bytes()); assert len(c)==len(set(c)) and set(c)==set(a)|set(b)
def pin(raw):
 tree=ast.parse(raw.decode('utf-8')); node=next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='PINNED_SB_RESTRICTED'); return ast.literal_eval(node.value)
oldpin=pin(stages[scope][2]); incomingpin=pin(stages[scope][3]); newpin=pin((repo/scope).read_bytes()); assert set(newpin)==set(oldpin)|set(incomingpin) and len(newpin)==len(set(newpin))
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,*paths[1:]],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr}); (e/'conflict-static.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert done.returncode==0,(done.stdout,done.stderr)
proof={'incoming_published':expected,'parent':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,encoding='utf-8').strip(),'conflicts':paths,'all_parent_grants_exact_union':True,'all_parent_restricted_pins_exact_union':True,'manifest_rows':len(merged['file']),'manifest_exact_parent_row_union':True,'all_manifest_blob_hashes_match':True,'source_sha256':{p:hashlib.sha256((repo/p).read_bytes()).hexdigest() for p in paths},'native_inputs_qualification':'PENDING; no prior unchanged-test-AST inferred behavior'}
(e/'resolution-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
h=repo/'docs/HANDOFF.md'; lines=h.read_text(encoding='utf-8').splitlines(); note=' PublishedSI5exact060b ordinarydependencyintegrated intoPR48ONLY; MF/scope_sb/tripwires conflictsresolved exactparentrow/grant/restrictedpinunion, '+str(len(merged['file']))+'MFrowsallhashmatch; stage1/2/3bytes+resolution-proof retained at published-si5-integration-20261030. Actualsbx.Seams.attest_handlers/tabletransport andLedger/Web APIs nowpresent; nativeinputqualificationUNRUN, no wholePR49/mainmerge/readinessclaim. SI7worker existingledger.py/web.py lease released only after thiscommit, newcharter3paths retained. ROOTsbxcomposition reserved. Nextqualify dependency inputs+architecture/SI6Aaffected and implementactualports.'
for prefix in ('- **P6 integrated startup CURRENT CLAIM','| P6 parallel SI7 charter persistence and authenticated acts |'):
 i=next(i for i,l in enumerate(lines) if l.startswith(prefix)); lines[i]=lines[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=next(i for i,l in enumerate(lines) if l.startswith('- 2026-10-30:')); lines[i]='- 2026-10-30: يعمل مساعدان علىCoreوالصورة، وأصبح أساسSI5المنشور مدمجًا فيفرع السادسة لبدءالميثاق. حُفظت جهتا تعارضات الدمج وتحقق اتحادها؛ فحص الربط باقٍ، ولا دمج للطلب غير المكتمل فيmainولا إغلاق للمرحلة.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add',*paths,'docs/HANDOFF.md'],cwd=repo,check=True)
subprocess.run(['git','commit','-m','merge(p6): integrate the exact published SI5 prerequisite without main acceptance'],cwd=repo,check=True)
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=repo,check=True)
