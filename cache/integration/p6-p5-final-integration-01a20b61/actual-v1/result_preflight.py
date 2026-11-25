import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args();A=Path(__file__).resolve().parent;O=A/'normal-main-static'
def git(*args):return subprocess.check_output(['git','-C',str(a.repo),*args])
assert a.head=='f810e5d87ca8e3f14d69872876eb8dbadb3a2df3' and git('rev-parse','HEAD').decode().strip()==a.head
assert not git('diff','HEAD','--name-only','--','.',':(exclude)docs/**').strip()
assert set(git('diff','--name-only').decode().splitlines())=={'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
assert not git('diff','--cached','--name-only').strip() and not git('ls-files','--others','--exclude-standard').strip()
process=json.loads((O/'PROCESS.json').read_text());assert process['terminal'] and process['exit']==0 and process['source_unchanged'] and process['tool_unchanged']
assert (O/'mypy-complete-report/stdout.txt').read_text().strip()=='Success: no issues found in 670 source files'
assert not (O/'mypy-complete-report/stderr.txt').read_bytes()
archive=json.loads((O/'ARCHIVE.json').read_text());path=Path(archive['path']);assert hashlib.sha256(path.read_bytes()).hexdigest()==archive['sha256']=='dbb4855b25e0cdfaeffe42a42fad375f707b28e3d96813f204c5d3bf2c60cec5'
with zipfile.ZipFile(path) as z:
 assert len(z.namelist())==6 and len(set(z.namelist()))==6 and z.testzip() is None
 for name in z.namelist():assert z.read(name)==(O/name).read_bytes()
assert b'EXPLICIT RETURN' in (a.repo/'docs/HANDOFF.md').read_bytes().split(b'\n\n',1)[0]
print(json.dumps({'static_terminal_GREEN':True,'source_unchanged_docs_only_result':True,'archive_verified':True}))
