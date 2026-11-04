from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **P6 actual connection-worker parent-death guard kernel checks CLAIM (ROOT01a187fc / p6_helper_runtime / win-naji):** Cache-onlyNEWtests/unit/deploy/test_brain_worker_parent_death.py; actualunchangeddeploy/router/brain_spawn_helper.py::_worker_identity/_death_signal on realisolatedLinuxfork/parentdeath/rawstatus+pidfd/reaping, ordinaryUID1000. Exerciseguardbefore/afteroriginalparentdeathandpositivecontrol withoutfakegetppid/prctl/Rootmetadata. IsolatedcoordinatorownsONLYtestchildren/subreaperrestore/no foreignsignals; no Rootmanual/RouterOS/provider/network/credentials. DirectprimitiveevidenceONLY; fullRootbirth-beforepidfd/spawn/UIDdrop/SF1/IMAGE/P0 stillOPEN, no wholeRootclosureclaim. Officialkernelprimarydocs/read native testselectors/static first; <=400actualallfilesorHELD; Rootnativepaired/review/gatesNEXT.\n',1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| P6 connection-worker parent death kernel controls | ROOT01a187fc / p6_helper_runtime / win-naji | NEWcache-onlyrealUID1000forkguard tests on unchangedhelper; no fakegetppid/Rootapproval; wholeRootbirthwindow/P0 stillOPEN; Rootnative/review/gatesNEXT. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: claim native parent-death guard controls for Phase6'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
