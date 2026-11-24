"""Read only process state for the exact owned diagnostic container; never signal."""
from pathlib import Path
import json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');O=C/'.cache/integration/p6-phase-join-01a20b61/4c-runtime-observations-v1';O.mkdir(parents=True,exist_ok=True)
cid='bb3ae99b4f92';label='P6-DEFAULT-H3-4C23-B-20261124'
check=subprocess.run(['docker','inspect','--format','{{index .Config.Labels "trader.linux-gate.label"}} {{index .Config.Labels "trader.linux-gate.step"}}',cid],capture_output=True,check=True)
assert check.stdout.decode().strip()==label+' pytest-B'
program=r'''import json,os
from pathlib import Path
rows=[]
for p in Path('/proc').iterdir():
 if not p.name.isdecimal():continue
 try:
  status={k:v.strip() for line in (p/'status').read_text(encoding='ascii').splitlines() if ':' in line for k,v in [line.split(':',1)] if k in {'Name','State','Pid','PPid','Threads'}}
  raw=(p/'stat').read_text(encoding='ascii');fields=raw[raw.rfind(')')+2:].split()
  status['utime_ticks']=int(fields[11]);status['stime_ticks']=int(fields[12]);status['wchan']=(p/'wchan').read_text(encoding='ascii').strip()
  rows.append(status)
 except FileNotFoundError:continue
print(json.dumps({'processes':rows,'clock_ticks_per_second':os.sysconf('SC_CLK_TCK'),'environment_or_cmdline_read':False,'signals_or_mutations':False},sort_keys=True))'''
done=subprocess.run(['docker','exec',cid,'/usr/local/bin/python3.14','-I','-B','-c',program],capture_output=True)
out=O/'PROCESS-STATE-1.json';assert not out.exists();out.write_bytes(done.stdout);(O/'PROCESS-STATE-1.stderr').write_bytes(done.stderr)
print(done.stdout.decode(errors='replace'));assert done.returncode==0
