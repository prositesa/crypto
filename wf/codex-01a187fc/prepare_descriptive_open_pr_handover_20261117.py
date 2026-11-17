from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';GH='C:/Program Files/GitHub CLI/gh.exe';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');H=lambda b:hashlib.sha256(b).hexdigest();OLD=b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
def git(*a):return subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
prs=json.loads(subprocess.check_output([GH,'pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,title,url,headRefName,headRefOid,baseRefName,isDraft,updatedAt'],cwd=R,env=env));records=[]
for pr in prs:
    row=dict(pr);census=git('ls-tree','-r','-z',pr['headRefOid']);row['handoff_source_verified_as_current_result']=False
    if census.returncode:
        row['record_status']='OBJECT_NOT_LOCAL_NO_FETCH_OR_BODY_READ';row['next_read_only_command']=f'gh pr view {pr["number"]} --repo prositesa/crypto --json headRefOid,body';records.append(row);continue
    aliases=[];doc=None;count=0
    for entry in census.stdout.split(b'\0'):
        if not entry:continue
        fields,name=entry.split(b'\t',1);mode,kind,oid=fields.split();count+=1
        if oid==OLD or name==b'deploy/router/bootstrap.toml':aliases.append(name.decode('utf-8'))
        if name==b'docs/HANDOFF.md':doc=(kind,oid)
    row['complete_tree_metadata_count']=count;row['protected_alias_NAMES_ONLY_excluded']=aliases
    if doc is None or doc[0]!=b'blob'or doc[1]==OLD:
        row['record_status']='NO_SAFE_HANDOFF_BODY';records.append(row);continue
    body=git('cat-file','blob',doc[1].decode());assert body.returncode==0;text=body.stdout.decode('utf-8');lines=text.splitlines();pattern=re.compile(r'(?i)(?:PR\s*#?|#)'+str(pr['number'])+r'(?![0-9])');board=[line for line in lines if line.startswith('|')and pattern.search(line)];answers=[line for line in lines if line.startswith('ANSWER ')and pattern.search(line)]
    row['branch_handoff_blob_oid']=doc[1].decode();row['branch_handoff_sha256']=H(body.stdout);row['record_status']='RECORDED_BRANCH_HANDOFF_EXCERPTS_NOT_NEW_ACCEPTANCE';row['branch_board_records']=board[:8];row['branch_answer_records']=answers[:2];row['next_read_only_command']=f'git show {pr["headRefOid"]}:docs/HANDOFF.md';row['last_result_credit']='Only retained explicitlyqualifiedevidence; these excerpts may be historical/superseded. Unknownlatestreceipt isverificationdebt, NOTGREEN.';records.append(row)
refs=git('for-each-ref','--format=%(refname)%09%(objectname)','refs/heads');assert refs.returncode==0
j={'at':datetime.now(timezone.utc).isoformat(),'kind':'DESCRIPTIVE_SNAPSHOT_NOT_HANDOVER_NOT_CLAIM_RELEASE_NOT_FIXED_FUTURE_PLAN','open_prs':records,'local_branches_name_oid_ONLY':refs.stdout.decode('utf-8').splitlines(),'source_protection':'EachGitTreewholeNAME/OIDpass BEFOREexactpublicHANDOFFblobonly; old007735/actualbootstrapaliases excluded, neverstat/read/hash/materialize; no credentials/transcripts/untrackedstatus/fetch','interpretation':'Exactopenheads/currentGitmetadata; branchHFexcerpts are recordedcontext notinventedlatestacceptance. FinalONEhandoffwilloverride181/206/207withfreshqualifiedreceipts.'}
p=TA/'HANDOVER_OPEN_PRS_AND_BRANCH_RECORDS_20261117.json';out=json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8')
with p.open('xb')as f:f.write(out)
print(json.dumps({'path':str(p),'sha256':H(out),'open_count':len(records),'local_branch_count':len(j['local_branches_name_oid_ONLY']),'bytes':len(out)}),flush=True)
