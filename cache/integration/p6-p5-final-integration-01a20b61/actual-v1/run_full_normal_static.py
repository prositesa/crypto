"""One original full normal-main static run. No runtime, qualifier or native."""
import argparse,hashlib,importlib.util,json,subprocess,sys,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--head',required=True);a=p.parse_args()
C=Path('C:/Users/NSDAA/CRYPTO');W=C/'.claude/worktrees/p6-p5-final-union-01a20b61';A=Path(__file__).resolve().parent;O=A/'normal-main-static'
BASE='ccf08ed81bc201191ff03377b89ea63e86254cf2';PG=C/'_wf/claude-85437152/pregate.py';TOOL='15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc'
spec=importlib.util.spec_from_file_location('original_static_receipt',PG.with_name('run_with_receipt.py'));assert spec and spec.loader
receipt=importlib.util.module_from_spec(spec);spec.loader.exec_module(receipt)
before=receipt.ident(W);assert before['head']==a.head and not before['status_porcelain']
assert hashlib.sha256(PG.read_bytes()).hexdigest()==TOOL
assert subprocess.check_output(['git','-C',str(W),'merge-base',BASE,'HEAD']).decode().strip()==BASE
O.mkdir(exist_ok=False)
cmd=[sys.executable,'-I',str(PG),str(W),'--base',BASE]
receipt.write_json(O/'COMMAND.json',{'head':a.head,'base':BASE,'argv':cmd,'tool_sha256':TOOL,'static_only':True,'qualifying_runtime_or_native':False})
receipt.write_json(O/'SOURCE-BEFORE.json',before)
with (O/'stdout.txt').open('xb') as stdout,(O/'stderr.txt').open('xb') as stderr:
 child=subprocess.Popen(cmd,cwd=C,stdout=stdout,stderr=stderr,env=receipt.ENV)
 receipt.write_json(O/'PROCESS.json',{'pid':child.pid,'head':a.head,'terminal':False})
 code=child.wait()
after=receipt.ident(W);receipt.write_json(O/'SOURCE-AFTER.json',after)
held=receipt.unchanged(before,after) and hashlib.sha256(PG.read_bytes()).hexdigest()==TOOL
result={'pid':child.pid,'terminal':True,'exit':code if held else 3,'head':a.head,'base':BASE,'source_unchanged':held,'tool_unchanged':hashlib.sha256(PG.read_bytes()).hexdigest()==TOOL,'static_only':True,'runtime_B_A_native_phase':False,'owner11_adoption':False,'P7_R11_lease_source': 'original39b held; no hunk edit here'}
receipt.write_json(O/'PROCESS.json',result)
archive=O/'NORMAL-MAIN-STATIC-RESULT.zip'
members=sorted(x for x in O.iterdir() if x.is_file() and x!=archive)
with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
 for f in members:z.write(f,f.name)
with zipfile.ZipFile(archive) as z:
 assert len(z.namelist())==len(set(z.namelist())) and z.testzip() is None
 for f in members:assert z.read(f.name)==f.read_bytes()
receipt.write_json(O/'ARCHIVE.json',{'path':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'members':len(members),'CRC_all_member_bytes_verified':True})
print(json.dumps(result));print(json.dumps({'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}))
print((O/'stdout.txt').read_text(encoding='utf-8',errors='replace')[-14000:].encode('ascii','backslashreplace').decode())
raise SystemExit(result['exit'])
