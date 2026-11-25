import argparse,json,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args()
def git(*args):
 if args[0] in {'status','diff'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(a.repo),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
assert a.head=='a7300bcf79398162ae9bd8bac1044736d1ebcb3c' and git('rev-parse','HEAD').decode().strip()==a.head
assert git('branch','--show-current').decode().strip()=='codex/p6-public-okx-main-01a20b61'
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md'] and not git('diff','--cached','--name-only').strip()
assert not git('ls-files','--others','--exclude-standard').strip()
assert b'P6-PUBLIC-OKX-CURRENT-MAIN-ORDINARY-CLAIM-20261125' in (a.repo/'docs/HANDOFF.md').read_bytes()
print(json.dumps({'claim_only_source_unchanged':True,'protected_names':'UNREAD_UNQUALIFIED Git/index metadata only'}))
