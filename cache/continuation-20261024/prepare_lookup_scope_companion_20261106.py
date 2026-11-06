from pathlib import Path
import ast
import hashlib
import json
import subprocess
import textwrap

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup-scope-v4';assert not T.exists();T.mkdir()
PY=R/'.venv/Scripts/python.exe'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def normalize(text):
 tree=ast.parse(text)
 if isinstance(tree.body[0],ast.Expr) and isinstance(tree.body[0].value,ast.Constant):tree.body[0].value=ast.Constant('DOC')
 for node in ast.walk(tree):
  if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='Grant':
   assert len(node.args)==5
   node.args[3:]=[ast.Constant('PLAN'),ast.Constant('WHY')]
 return ast.dump(tree,include_attributes=False)
replacements={
 'current/claim/cancel/complete; authenticate native Core1001 before bytes.':
 'current/claim/cancel/complete or read-only ACCOUNTOP_METADATA_LOOKUP history/lookup-complete; authenticate native Core1001 before bytes.',
 'channel; never borrow STATUS purpose or report effect authority.':
 'channel; ACCOUNTOP_METADATA_LOOKUP persists UNKNOWN history only, with no STATUS, effect or cleanup authority.',
 'SI6A IMAGE helper descriptor custody':
 'SI6A IMAGE helper custody; Brain AMENDMENT 6 metadata lookup',
 'Authenticate fixed local IMAGE uid0 before any request or SCM_RIGHTS use.':
 'Authenticate fixed local IMAGE uid0 before requests; metadata lookup has no descriptor grant, effect or cleanup authority.',
 'Connect only to /run/brain/helper.sock with root custody and peer recheck.':
 'Connect only to /run/brain/helper.sock with root custody and peer recheck; distinct ACCOUNTOP_METADATA_LOOKUP uses fresh native authentication and one owned frame deadline.',
 'Send only on the fixed root-custody helper channel after actual uid0 authentication.':
 'Send only on the fixed root-custody helper channel after actual uid0 authentication; ACCOUNTOP_METADATA_LOOKUP reads exact retained bytes without RUN or held/debt mutation.',
 'distinct HUMAN ACCOUNTOP bytes.':
 'distinct HUMAN ACCOUNTOP or read-only ACCOUNTOP_METADATA_LOOKUP bytes; metadata reports never grant effects or cleanup.',
 'Return bounded STATUS facts or exact ACCOUNTOP current/claim/cancel/complete ACK ':
 'Return bounded STATUS facts, exact ACCOUNTOP ACK or separate ACCOUNTOP_METADATA_LOOKUP UNKNOWN-history ACK ',
 'after native peer and purpose-owner checks.':
 'after native peer and purpose-owner checks; metadata COMMITTED is persistence only, never cleanup authority.'
}
records={};results=[];found={k:0 for k in replacements}
for name in ('tests/architecture/rules/scope_sb.py','tests/architecture/rules/scope_brain.py'):
 b=(W/name).read_bytes();text=b.decode('utf-8')
 original=T/'originals'/name;original.parent.mkdir(parents=True,exist_ok=True);original.write_bytes(b)
 for old,new in replacements.items():
  found[old]+=text.count(old);text=text.replace(old,new)
 lines=[]
 for line in text.splitlines():
  s=line.strip();value=None
  if len(line)>100 and s.startswith('"'):
   try:value=ast.literal_eval(s.removesuffix(','))
   except (ValueError,SyntaxError):pass
  if isinstance(value,str):
   comma=',' if s.endswith(',') else ''
   if comma:lines.append('        (')
   indent='            '
   chunks=textwrap.wrap(value,width=78,break_long_words=False,break_on_hyphens=False)
   for i,chunk in enumerate(chunks):lines.append(indent+repr(chunk+(' ' if i<len(chunks)-1 else '')))
   if comma:lines.append('        ),')
  else:lines.append(line)
 text='\n'.join(lines)+'\n'
 assert normalize(text)==normalize(b.decode('utf-8'))
 formatted=subprocess.run([str(PY),'-I','-m','ruff','format','--stdin-filename',name,'-'],input=text.encode('utf-8'),cwd=W,capture_output=True,check=True).stdout
 assert normalize(formatted.decode('utf-8'))==normalize(b.decode('utf-8'))
 target=T/'files'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(formatted)
 for action in [('check',),('format','--check')]:
  run=subprocess.run([str(PY),'-I','-m','ruff',*action,'--stdin-filename',name,'-'],input=formatted,cwd=W,capture_output=True)
  results.append({'file':name,'action':action,'exit':run.returncode,'output':(run.stdout+run.stderr).decode('utf-8')})
 records[name]={'original':hashlib.sha256(b).hexdigest(),'candidate':sha(target)}
assert all(n>0 for n in found.values()),found
(T/'STATIC.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
assert all(x['exit']==0 for x in results),results
proof={'status':'ROOT_SCOPE_COMPANION_SOURCE_ONLY; NOT_NATIVE_OR_PHASE_APPROVAL','pins':records,
 'all_AST_except_moduleDoc_and_Grant_plan_reason_exact':True,'grant_path_rule_detail_identity_count_order_exact':True,
 'packages_restrictedPINNED_functions_unchanged':True,'new_raw_grant_rows':0,
 'new_semantic_purpose':'ACCOUNTOP_METADATA_LOOKUP distinct read-only fixed existing helper/attestd/Core endpoints; no new UID/socket/key/mount/restricted grants',
 'classification':'Runtime permission capability change remains >=CORE/TW7/SafeBox/IMAGE as applicable; companion text is not a gate waiver.',
 'actual_callsite_validation':'PENDING final source freezes; no oldsource AST/native pass reused as newmetadata approval',
 'effective_contract':'c4f81dc36ea88f4ddff9e4722c10c45cb38a38ae297c74a7a742704c612b3e7f',
 'claims':['742596bd3b83af12170a860e6c8e9aa2327e6674a6890acda02028d417fad5b0','ce77a62f6516dac4e906fbfa742b4fb3d412217fef0cf26dbf0dae1acf223027']}
(T/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
