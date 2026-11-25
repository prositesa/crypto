import argparse,hashlib,json,os,subprocess,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args();A=Path(__file__).resolve().parent;O=A/'bounded-static'
def git(*args):
 if args[0] in {'status','diff'}:args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(a.repo),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
assert a.head=='732c05baca10d0a0e9b70518a0ab3a1f29445a36' and git('rev-parse','HEAD').decode().strip()==a.head
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md'] and not git('diff','--cached','--name-only').strip()
assert not git('ls-files','--others','--exclude-standard').strip()
process=json.loads((O/'PROCESS.json').read_text());assert process['terminal'] and process['exit']==0 and process['source_unchanged'] and process['tool_unchanged']
assert (O/'mypy-complete-report/stdout.txt').read_text().strip()=='Success: no issues found in 3 source files'
j=json.loads((O/'ARCHIVE.json').read_text());zpath=Path(j['path']);assert hashlib.sha256(zpath.read_bytes()).hexdigest()==j['sha256']=='fb72c843e64a310ee2f2c2d871b223d85acf15b61e530e0e0effe55be34e72fc'
with zipfile.ZipFile(zpath) as z:
 assert len(z.namelist())==6 and len(set(z.namelist()))==6 and z.testzip() is None
 for n in z.namelist():assert z.read(n)==(O/n).read_bytes()
assert b'EXPLICIT RETURN' in (a.repo/'docs/HANDOFF.md').read_bytes().split(b'\n\n',1)[0]
print(json.dumps({'result_docs_only':True,'PG0_Mypy3_scope3_A1_held':True,'archive6verified':True}))
