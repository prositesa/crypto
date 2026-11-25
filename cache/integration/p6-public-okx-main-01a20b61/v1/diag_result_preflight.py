import argparse,hashlib,json,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args();A=Path(__file__).resolve().parent
def git(*args):
 if args[0] in {'status','diff'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(a.repo),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
assert a.head=='1d32b5f2ca30b6e1c27965151874720ec93f88d4' and git('rev-parse','HEAD').decode().strip()==a.head
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md'] and not git('diff','--cached','--name-only').strip()
assert not git('ls-files','--others','--exclude-standard').strip()
for leg,count in [('B',84),('A',50)]:
 r=json.loads((A/f'CONTEXT-{leg}-RESULT.json').read_text());assert r['exit']==0 and r['outcomes']=={'passed':count} and r['head']==a.head and not r['remaining_owned_containers']
 assert hashlib.sha256(Path(r['archive']).read_bytes()).hexdigest()==r['archive_sha256']
c=json.loads((A/'CONTEXT-OWNED-CLEANUP.json').read_text());assert c['registration_absent'] and not c['remaining_owned_containers'] and c['original_q_cleanup_used']
assert b'EXPLICIT RETURN' in (a.repo/'docs/HANDOFF.md').read_bytes().split(b'\n\n',1)[0]
print(json.dumps({'actual_B84_A50_archived_ownedcleanup':True,'source_unchanged_docs_only':True}))
