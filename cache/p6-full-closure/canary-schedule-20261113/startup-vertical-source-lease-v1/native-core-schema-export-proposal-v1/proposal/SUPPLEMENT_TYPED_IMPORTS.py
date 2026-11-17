from pathlib import Path
from datetime import datetime,timezone
import ast,json,hashlib,subprocess
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');T=P/'typed_inputs';W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1');H='06eccff6bc09791d1f1712142549e46038514d6e'
def sha(x):return hashlib.sha256(x).hexdigest()
manifest=json.loads((P/'TYPED_INPUTS.json').read_text(encoding='utf-8'));assert not [p for p,v in manifest['rows'].items() if v['index_oid'].startswith('007735')]
pending=['deploy.router.brain_release','scripts.linux_uid_peer_fixture'];seen=set();rows={}
while pending:
    module=pending.pop()
    if module in seen or not module.startswith(('deploy','scripts')):continue
    seen.add(module)
    for index in range(1,len(module.split('.'))):pending.append('.'.join(module.split('.')[:index]))
    candidate=module.replace('.','/')
    paths=[candidate+'.py',candidate+'/__init__.py']
    metadata=subprocess.run(['git','ls-tree',H,'--',*paths],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').splitlines()
    for line in metadata:
        meta,name=line.split('\t',1);mode,kind,oid=meta.split();assert kind=='blob' and name.endswith('.py');assert not oid.startswith('007735'), 'UNREAD protected OID alias: '+name
        raw=subprocess.run(['git','show',H+':'+name],cwd=W,capture_output=True,check=True).stdout
        target=T/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);rows[name]={'mode':mode,'git_oid':oid,'sha256':sha(raw),'bytes':len(raw)}
        tree=ast.parse(raw.decode('utf-8'));package=module if name.endswith('/__init__.py') else module.rsplit('.',1)[0] if '.' in module else ''
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):pending.extend(x.name for x in node.names if x.name.startswith(('deploy','scripts')))
            elif isinstance(node,ast.ImportFrom):
                if node.level:
                    parts=package.split('.') if package else []
                    root='.'.join(parts[:len(parts)-node.level+1]);base='.'.join(x for x in (root,node.module) if x)
                else:base=node.module or ''
                if base.startswith(('deploy','scripts')):
                    pending.append(base);pending.extend(base+'.'+x.name for x in node.names if x.name!='*')
out={'at':datetime.now(timezone.utc).isoformat(),'status':'FINITE_FROZEN_PUBLIC_PY_TYPED_IMPORT_SUPPLEMENT_NO_STUBS','source_HEAD':H,'rows':rows,'initial_mypy9_REFUSAL_log_sha256':'3abfb4182d7d31233de9019c0d34a2f86784af506a524ff61c5dce8a54f9ba18','reason':'Original test dependency imports deploy.router.brain_release and scripts.linux_uid_peer_fixture were absent from Python-only cache. Only explicit .py module closure and package parents copied from frozen public Git objects after OID metadata screening. No source edits/product imports/no template/deploy config/fullpack reads.','forbidden_OID_prefix_007735_screened_before_blob':True,'original_2081_rows_also_metadata_screened':True}
(P/'TYPED_IMPORT_SUPPLEMENT.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({'count':len(rows),'paths':list(rows),'sha256':sha((P/'TYPED_IMPORT_SUPPLEMENT.json').read_bytes())},indent=2))
