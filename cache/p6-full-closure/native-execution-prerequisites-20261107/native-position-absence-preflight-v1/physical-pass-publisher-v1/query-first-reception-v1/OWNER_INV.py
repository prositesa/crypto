"""Readonly current open-PR/registered-active-worktree node overlap inventory."""
import ast
import json
import hashlib
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).parent
FILE='src/trader/store/repos/execution.py'
NODE='_ownership_order_projection'
GH='C:/Program Files/GitHub CLI/gh.exe'
def run(command,cwd=ROOT):
    return subprocess.run(command,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
def node_hash(body):
    tree=ast.parse(body)
    node=next((n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==NODE),None)
    return None if node is None else hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()
result=run([GH,'pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,headRefName,headRefOid,isDraft'])
assert result.returncode==0,result.stderr.decode('utf-8',errors='replace')
prs=json.loads(result.stdout)
assert len(prs)<100,'PR pagination must not silently truncate'
branches={p['headRefName']:p for p in prs}
listing=run(['git','worktree','list','--porcelain'])
assert listing.returncode==0
worktrees=[]
for block in listing.stdout.decode('utf-8').strip().split('\n\n'):
    rows=dict(line.split(' ',1) for line in block.splitlines() if ' ' in line)
    branch=rows.get('branch','').removeprefix('refs/heads/')
    if branch in branches or rows.get('worktree','').replace('\\','/')==str(ROOT):
        worktrees.append((rows['worktree'],branch,rows.get('HEAD')))
def inspect(row):
    path,branch,head=row
    out={'worktree':path,'branch':branch,'local_head':head,'pr':branches.get(branch)}
    status=run(['git','-C',path,'status','--porcelain=v1','--untracked-files=no','--',FILE])
    out['status_exit']=status.returncode
    if status.returncode:
        out['inventory_error']=status.stderr.decode('utf-8',errors='replace')
        return out
    out['file_status']=status.stdout.decode('utf-8').splitlines()
    original=run(['git','-C',path,'show','HEAD:'+FILE])
    if original.returncode==0:
        out['committed_node_ast_sha256']=node_hash(original.stdout.decode('utf-8'))
        if out['file_status']:
            try:
                out['working_node_ast_sha256']=node_hash((Path(path)/FILE).read_text(encoding='utf-8'))
                out['node_uncommitted_changed']=out['working_node_ast_sha256']!=out['committed_node_ast_sha256']
            except (OSError,UnicodeError,SyntaxError) as failure:
                out['inventory_error']=repr(failure)
    else:
        error=original.stderr.decode('utf-8',errors='replace')
        if "does not exist in 'HEAD'" in error:
            out['file_in_this_head']='ABSENT_VERIFIED_BY_GIT_TREE'
            out['git_absence_response']=error
        else:
            out['file_in_this_head']='GIT_OBJECT_UNREADABLE'
            out['inventory_error']=error
    return out
with ThreadPoolExecutor(max_workers=6) as pool:
    rows=list(pool.map(inspect,worktrees))
pr_nodes=[]
for pr in prs:
    result=run(['git','show',pr['headRefOid']+':'+FILE])
    row={'number':pr['number'],'head':pr['headRefOid'],'branch':pr['headRefName']}
    if result.returncode==0:
        row['node_ast_sha256']=node_hash(result.stdout.decode('utf-8'))
    else:
        error=result.stderr.decode('utf-8',errors='replace')
        if 'does not exist in' in error or 'exists on disk, but not in' in error:
            row['file']='ABSENT_VERIFIED_BY_GIT_TREE'
        else:
            row['inventory_error']=error
    pr_nodes.append(row)
claims=[]
for line in (ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines():
    if line.startswith('|') and any(word in line.lower() for word in ('ownership','order-machine','native order','native primary','e13/e17','query')):
        claims.append(line)
data={
    'grade':'READONLY_CURRENT_OPEN_PR_REGISTERED_WORKTREE_NODE_OWNERSHIP_PRECHECK_NOT_A_RELEASE',
    'file':FILE,'node':NODE,'open_prs':prs,'active_registered_worktrees_inspected':rows,
    'actual_open_pr_head_nodes':pr_nodes,
    'dirty_node_candidates':[r for r in rows if r.get('node_uncommitted_changed')],
    'inventory_errors':[r for r in rows+pr_nodes if r.get('inventory_error')],
    'canonical_current_claim_rows':claims,
    'scope':'Current open-PR branches plus canonical main only; dormant historical worktrees not inventoried. Inherited file overlap is not an active node lease. Root explicitly owns broader mapper/supplier contract and must confirm its released node; no other branch edited.',
}
(Q/'OWNER_INV.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8',newline='\n')
print('OWNER_INV_SHA',hashlib.sha256((Q/'OWNER_INV.json').read_bytes()).hexdigest())
print('openPRs',len(prs),'activeworktrees',len(rows),'dirtynodecandidates',len(data['dirty_node_candidates']),'inventoryerrors',len(data['inventory_errors']))
