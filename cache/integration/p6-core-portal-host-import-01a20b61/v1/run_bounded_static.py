"""One unchanged official full pre-gate, bounded to actual public4 vs Roota730."""
import hashlib,importlib.util,json,subprocess,sys,zipfile
from pathlib import Path
C=Path('C:/Users/NSDAA/CRYPTO');A=Path(__file__).resolve().parent;W=C/'.claude/worktrees/p6-core-portal-host-import-01a20b61';O=A/'bounded-static';H='66488808ed24257d6cdec9c03cad1c82d576f023';B='e6da23e7697c4a26d212c474536696e50880c976';PG=C/'_wf/claude-85437152/pregate.py';S='15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc'
spec=importlib.util.spec_from_file_location('original_bounded_static_receipt',PG.with_name('run_with_receipt.py'));assert spec and spec.loader
receipt=importlib.util.module_from_spec(spec);spec.loader.exec_module(receipt)
before=receipt.ident(W);assert before['head']==H and not before['status_porcelain'];assert hashlib.sha256(PG.read_bytes()).hexdigest()==S
assert subprocess.check_output(['git','-C',str(W),'merge-base',B,'HEAD']).decode().strip()==B
O.mkdir(exist_ok=False);cmd=[sys.executable,'-I',str(PG),str(W),'--base',B]
receipt.write_json(O/'COMMAND.json',{'head':H,'base':B,'argv':cmd,'tool_sha256':S,'full_original_preGate_bounded_actual_delta':True,'runtime_qualifying_or_native':False})
receipt.write_json(O/'SOURCE-BEFORE.json',before)
with (O/'stdout.txt').open('xb') as out,(O/'stderr.txt').open('xb') as err:
 p=subprocess.Popen(cmd,cwd=C,stdout=out,stderr=err,env=receipt.ENV);receipt.write_json(O/'PROCESS.json',{'pid':p.pid,'head':H,'terminal':False});code=p.wait()
after=receipt.ident(W);receipt.write_json(O/'SOURCE-AFTER.json',after);held=receipt.unchanged(before,after) and hashlib.sha256(PG.read_bytes()).hexdigest()==S
r={'pid':p.pid,'terminal':True,'exit':code if held else 3,'head':H,'base':B,'source_unchanged':held,'tool_unchanged':hashlib.sha256(PG.read_bytes()).hexdigest()==S,'runtime_B_A_native_or_phase':False,'owner11_adoption':False}
receipt.write_json(O/'PROCESS.json',r)
archive=O/'BOUNDED-STATIC-RESULT.zip';files=sorted(x for x in O.iterdir() if x.is_file() and x!=archive)
with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
 for f in files:z.write(f,f.name)
with zipfile.ZipFile(archive) as z:
 assert len(z.namelist())==len(set(z.namelist())) and z.testzip() is None
 for f in files:assert z.read(f.name)==f.read_bytes()
receipt.write_json(O/'ARCHIVE.json',{'path':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'members':len(files),'allCRC_memberbytes_verified':True})
print(json.dumps(r));print(json.dumps({'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}));print((O/'stdout.txt').read_text(encoding='utf-8',errors='replace')[-12000:].encode('ascii','backslashreplace').decode());raise SystemExit(r['exit'])
