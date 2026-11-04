from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
out=root/'.cache/p6-full-closure/p5-report-wait-key-20261104/evidence-row-repair'
out.mkdir(exist_ok=False)
old_run=json.loads((root/'.cache/p5-report-wait-key-first1/P5-REPORT-WAIT-KEY-ARM-router-result.json').read_text(encoding='utf-8'))
assert old_run['exit']==1 and old_run['pack_exact_frozen_Git_tree'] and not old_run['after']
assert old_run['summary']['steps']['pytest-B']['report']['outcomes']=={'failed':1,'passed':559}
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='44ae3eaff4e543ee03a3daf57b2ce61b0e8a7f7c'
name='docs/evidence/step-1b/config-deferred-keys-and-bounds.md'
path=work/name
raw=path.read_bytes()
(out/'before-evidence.md').write_bytes(raw)
text=raw.decode('utf-8')
lines=text.splitlines(keepends=True)
removed=[line for line in lines if line.startswith('| `exec.report_wait_ms` |')]
assert len(removed)==1 and '| 5 | 8000 |' in removed[0]
path.write_text(''.join(line for line in lines if line not in removed),encoding='utf-8',newline='\n')
assert 'RD-Q-33' not in removed[0] and 'exec.entry.resting_allowed' not in removed[0]
new=path.read_bytes()
assert new==raw.replace(removed[0].encode('utf-8'),b'',1)
source_names=['src/trader/config/keys.py','src/trader/config/deferred.py','tests/unit/config/test_properties.py','tests/unit/config/test_report_wait_key.py']
ready=json.loads((out.parent/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((work/item).read_bytes()).hexdigest()==ready['files'][item]['sha256'] for item in source_names)
proof={'actual_original_ARM':'559PASS1FAIL onlygeneratedevidencetable mismatch, raw9722bc8f/source2045ZIP5bd398held; no wholeupgrade','repair':'Remove exactlytheone obsolete report_wait_ms8000 deferredtable row, all productcode+alltestbytes identical44a','removed_row':removed[0],'before_sha256':hashlib.sha256(raw).hexdigest(),'after_sha256':hashlib.sha256(new).hexdigest(),'retained559':'Exact all code/tests +only one irrelevant evidence table row removed; other table readers target RDQ33/resting unaffected; failed rendering case mustrun','next':'ONLYoriginalfailed rendering test on bothnativelegs; no passed559replay','phase_closed':False}
(out/'REPAIR-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
path=work/'docs/HANDOFF.md'
old=path.read_bytes()
text=old.decode('utf-8')
prefix='- **P5 E11 existing report-wait key promotion CLAIM '
rows=text.splitlines()
matches=[i for i,line in enumerate(rows) if line.startswith(prefix)]
assert len(matches)==1
rows[matches[0]]='- **P5 E11 report-wait key CURRENT (ROOT01a187fc / win-naji):** ExistingH/8000EX03 promoted44a/scopedstatic3GREEN/SAME350002sourceboundedCLOSED. ActualARM559PASS1FAIL/raw9722bc8f/2045ZIP5bd398; onlyobsoletegeneratedevidencetable row failed. RemoveEXACTone report_wait row/all productcode+alltestbytesheld44a; failedrenderingcaseONLYnativeNEXT, retain559underexplicitinputbridge, x86oldsourcequeued. OriginalRuff4/ARMREDheld; no rollback/deadlinetransaction promise, finalCORE400/currentgates/SAMErowremedy/main/phaseOPEN.'
assert path.read_bytes()==old
path.write_text('\n'.join(rows)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',name],cwd=work,check=True)
subprocess.run(['git','commit','-m','docs(config): remove promoted report wait from deferred evidence'],cwd=work,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip(),'proof':proof}))
