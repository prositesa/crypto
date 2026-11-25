import argparse,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args()
def git(*args):return subprocess.check_output(['git','-C',str(a.repo),*args])
assert a.head=='805a4d86464e1b5b46665870f8e0e72d5e54ca11' and git('rev-parse','HEAD').decode().strip()==a.head
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md']
assert not git('diff','--cached','--name-only').strip() and not git('ls-files','--others','--exclude-standard').strip()
assert b'P6-CURRENT-MAIN-PUBLIC7-ORDINARY-ADOPTION-CLAIM-20261125' in (a.repo/'docs/HANDOFF.md').read_bytes()
print(json.dumps({'source_held_before_new_main_adoption':True}))
