import ast,hashlib,json,pathlib
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2');p7=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-native-control');core=b.parent
vendor=p7.parent/'brain-approved-vendor-control'
sha=lambda s:hashlib.sha256(s.encode('utf-8')).hexdigest()
def nodes(p):
 text=p.read_text(encoding='utf-8');result={}
 for n in ast.parse(text).body:
  name=n.name if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) else n.target.id if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) else n.targets[0].id if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) else None
  if name:result[name]=ast.get_source_segment(text,n)
 return result
changes=[];mapping={};ambiguity=[]
for name in ['scripts/linux_gate.py','scripts/linux_si9_root_control.py']:
 final=nodes(b/'candidate'/name)
 for label,root in [('actual-f7',core/'union-d9-v1/context-f7'),('coherent7',core/'union-d9-v1/candidate'),('vendor-before',vendor/'before'),('vendor-candidate',vendor/'candidate'),('p7-before',p7/'before'),('p7-candidate',p7/'candidate'),('core-before',core/'before'),('core-proposal',core/'proposal-v1')]:
  p=root/name
  if not p.is_file():continue
  for node,old in nodes(p).items():
   if node not in final or old==final[node]:continue
   prior,current=sha(old),sha(final[node]);key=(name,node)
   if prior in mapping and mapping[prior]['current']!=current:ambiguity.append(prior)
   mapping[prior]={'current':current,'path':name,'node':node,'origin':label}
assert not ambiguity,ambiguity
# Never reinterpret the retained incident's historical whole-file source pins.
assert '80573aaa89a60cacfce724b81ab51e5bfd2367a131a0a85aaadfe106753aae8f' not in mapping
consumers=[]
for path in sorted((b/'candidate/tests/unit/scaffold').glob('test_linux_gate*.py')):
 text=path.read_text(encoding='utf-8');before=text;rows=[]
 for prior,row in mapping.items():
  if prior in text:
   count=text.count(prior);text=text.replace(prior,row['current']);rows.append({'before':prior,'after':row['current'],'occurrences':count,'source_path':row['path'],'source_node':row['node'],'known_origin':row['origin']})
 if rows:path.write_text(text,encoding='utf-8',newline='\n');consumers.append({'path':path.relative_to(b/'candidate').as_posix(),'rows':rows})
record={'mode':'actual AST-segment source consumers only; no wholefile/historical pin rewrite','cases':7,'changed_hash_consumers':consumers,'historical_incident80573_8bcc':'HELD_UNCHANGED; incidentcontroller not in ownedpaths','runtime':'UNRUN'}
(b/'prep/HASH-CONSUMERS.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'files':len(consumers),'rows':sum(len(c['rows']) for c in consumers),'consumed_nodes':sorted({r['source_node'] for c in consumers for r in c['rows']})},indent=2))
