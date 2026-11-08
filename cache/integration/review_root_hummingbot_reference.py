from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/external-components-20261107/hummingbot-20261108/current-p5'
def sha(data):return hashlib.sha256(data).hexdigest()
report=json.loads((Q/'CURRENT_P5_REFERENCE_DISPOSITION_E11.json').read_text(encoding='utf-8'))
assert sha((Q/'CURRENT_P5_REFERENCE_DISPOSITION_E11.json').read_bytes())=='917ce5e96b70557e7a72156924c9702e87978d37597be4824ad2371199b7dc7d'
packet=json.loads((Q/'SOURCE_PROOF_E11.json').read_text(encoding='utf-8'))
for name,digest in packet['files'].items():assert sha((Q/name).read_bytes())==digest,name
manifest=json.loads((Q/'SOURCE_NODE_MANIFEST.json').read_text(encoding='utf-8'))
anchors={};nodes=0;tests=0
for file in manifest['files']:
    data=(Q/'primary'/file['path']).read_bytes() if file['ref']==report['upstream_pin'] else subprocess.check_output(['git','show',file['ref']+':'+file['path']],cwd=R)
    assert sha(data)==file['file_sha256'],file['path']
    tree=ast.parse(data.decode('utf-8'));lines=data.decode('utf-8').splitlines()
    actual={}
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            first=min([node.lineno]+[d.lineno for d in getattr(node,'decorator_list',[])])
            actual[node.name,first]=(node,'\n'.join(lines[first-1:node.end_lineno]))
    for node in file['nodes']:
        original,source=actual[node['name'],node['start']]
        assert source==node['source'] and sha(ast.dump(original,include_attributes=False).encode('utf-8'))==node['ast_sha256']
        anchors[file['ref'],file['path'],node['name'],node['start']]=node['ast_sha256'];nodes+=1;tests+=node['name'].startswith('test_')
for row in report['rows'][:14]:
    assert row['disposition']=='REFERENCE_ONLY' and row['measured_source_comparison'] and row['remaining_capture_or_acceptance']
    for group in ['upstream_primary_anchors','actual_native_anchors']:
        assert row[group]
        for a in row[group]:assert anchors[a['ref'],a['path'],a['node'],a['start']]==a['ast_sha256']
assert nodes==103 and len(manifest['files'])==26 and tests==49
assert report['disposition_counts']=={'ADOPTED':0,'REFERENCE_ONLY':14,'NOT_SELECTED':5}
assert (Q/'primary/LICENSE').read_text(encoding='utf-8').lstrip().startswith('Apache License')
for f,key in [('.cache/p5-design/PLAN.md','current_plan_sha256'),('.cache/brain-design/PLAN.md','current_brain_plan_sha256')]:assert sha((R/f).read_bytes())==report[key]
review={
'status':'CLOSED0_REFERENCE_DISPOSITION_ONLY',
'reviewer':'Root01a187fc, nonauthor of E11 reference report',
'report_sha256':sha((Q/'CURRENT_P5_REFERENCE_DISPOSITION_E11.json').read_bytes()),
'independently_qualified':{'immutable_files':26,'whole_source_nodes':nodes,'named_test_bodies':tests,'concrete_useful_reference_comparisons':14,'rejected_alternatives':5,'runtime_adopted':0},
'consumed_decisions':['Retain ACK/fill separation and durable conflict-checked trade idempotence','Retain late-fill liability, structured UNKNOWN/absence and native recovery; cacheTTL/lostcount/timeouts never authorize release or retry','Retain exchange-time and Q>R>S monotonic protection','Use linked weighted pools as comparison cases while retaining actual Clock/PROTECT/once-ticket owners','Retain side-specific precision, contract quantity and ctVal*ctMult','Retain actual commission separately from selected/observed fee inputs'],
'license_boundary':'Pinned root Apache2 verified; reference only, no code copy/install. Transitive/SBOM/native compatibility unqualified and no runtime adoption requested.',
'current_phase_exit':'P5 Hummingbot initial reference obligation delivered and independently reviewed with concrete native control links. Existing Source/STREAM/QUERY/SYSTEM/config/default/native/ARM/deploy acceptance remains OPEN under actual owners; no new implementation gap invented.',
'findings':[],
'limits':'Static source/reference review only.49 body identities include41native+8upstream; no new test passes/import/framework/code/runtime/deployment or phase closure. Nautilus P5 separate reference obligation still OPEN.',
}
(Q/'INDEPENDENT_ROOT_REFERENCE_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
p=R/'.cache/external-components-20261107/current-phase56/ACCEPTANCE.json';prior=p.read_bytes();a=json.loads(prior.decode('utf-8'));hb=a['phase5_additional_obligations']['Hummingbot'];hb['status']='REFERENCE_DELIVERY_AND_INDEPENDENT_DISPOSITION_COMPLETE';hb['review']=str((Q/'INDEPENDENT_ROOT_REFERENCE_REVIEW.json').relative_to(R)).replace('\\','/');hb['review_sha256']=sha((Q/'INDEPENDENT_ROOT_REFERENCE_REVIEW.json').read_bytes());hb['native_acceptance']='Existing owning native/default/ARM/deploy dependencies remain OPEN, no runtime adopted';assert p.read_bytes()==prior;p.write_text(json.dumps(a,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
