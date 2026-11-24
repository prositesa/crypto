import ast,json,pathlib,re
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61/union-vendor-v2');pattern=re.compile(r'(?ms)^<<<<<<< CURRENT-COHERENT7\n(.*?)^=======\n(.*?)^>>>>>>> APPROVED-VENDOR\n');reports=[]
for p in (b/'candidate').rglob('*.py'):
 s=p.read_text(encoding='utf-8');count=0
 def resolve(m):
  global count
  i=count;count+=1;a,z=m[1],m[2]
  if p.name=='linux_gate.py':return a+z
  if p.name=='test_linux_gate_retire.py':return a
  if p.name=='test_linux_gate_router.py':return a+'\n\n'+z
  if p.name=='test_linux_gate_precondition.py':
   if i==0:return a+z
   if i==1:return a
   if i==2:return a.replace('brain_cli: bool, core_trade: bool','brain_cli: bool, core_trade: bool, brain_cli_approved: bool = False').replace('    if core_trade:', '    if brain_cli_approved:\n        return "retire brain_cli_approved=True"\n    if core_trade:')
   if i==3:return z.replace('                brain_cli_approved: bool = False,','                brain_cli_approved: bool = False,\n                core_trade: bool = False,').replace('                        brain_cli_approved=brain_cli_approved,','                        brain_cli_approved=brain_cli_approved,\n                        core_trade=core_trade,')
   if i==4:return z+a
   if i==5:return z.replace('                        "cli-installed": "B",','                        "cli-installed": "B",\n                        "core-trade": "B",')
  raise RuntimeError((p,i))
 s=pattern.sub(resolve,s)
 if p.name=='test_linux_gate_precondition.py':s=s.replace('case in {gate.BRAIN_CLI_NATIVE_CASE, "core-trade"}', 'case in {gate.BRAIN_CLI_NATIVE_CASE, gate.BRAIN_CLI_APPROVED_NATIVE_CASE, "core-trade"}')
 assert not re.search(r'(?m)^(<<<<<<<|=======|>>>>>>>)',s),p;ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n');reports.append({'path':p.relative_to(b/'candidate').as_posix(),'resolved_blocks':count})
(b/'prep/RESOLUTION.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8');print(json.dumps(reports,indent=2))
