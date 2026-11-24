"""Preserve the two terminal native image observations and remove exact owned local logs."""
import hashlib
import json
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/autostart-recorder-20261123'
canonical=Path('C:/Users/NSDAA/CRYPTO')
evidence=canonical/'.cache/integration/autostart-recorder-20261123'
for label in ['DIAG-AUTOSTART-BOOT-5e5b-B','DIAG-AUTOSTART-RESTART-5e5b-B']:
    metadata=canonical/'.cache/integration/diagnostics'/label
    process=json.loads((metadata/'diagnostic.process.json').read_bytes())
    source=json.loads((metadata/'diagnostic.json').read_bytes())
    assert process['terminal'] and process['exit']==source['exit']==0
    assert source['head']==source['head_after']=='5e5ba79902424b9885f4bdfae2571a20b89731ca'
    logs=repo/'.cache/linux-gate'/label
    assert logs.resolve().parent==(repo/'.cache/linux-gate').resolve()
    observed=json.loads((logs/'run-0001/observed-results.json').read_bytes())
    summary=json.loads((logs/'run-0001/summary.json').read_bytes())
    assert observed['head']==source['head'] and not observed['pytest']
    assert summary['complete'] and summary['steps']['pytest-B']['report']['outcomes']=={'passed':1}
    files={}
    for prefix,folder in [('logs',logs),('metadata',metadata)]:
        assert not folder.is_symlink() and not folder.is_junction()
        for path in folder.rglob('*'):
            assert not path.is_symlink() and not path.is_junction()
            if path.is_file(): files[prefix+'/'+path.relative_to(folder).as_posix()]=path
    archive=evidence/(label+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as saved:
        for name,path in files.items(): saved.write(path,name)
    with zipfile.ZipFile(archive) as saved:
        assert saved.testzip() is None
        assert all(saved.read(name)==path.read_bytes() for name,path in files.items())
    (evidence/(label+'.summary.json')).write_bytes((logs/'run-0001/summary.json').read_bytes())
    for path in files.values():
        if logs in path.parents: path.unlink()
    for folder in sorted((p for p in logs.rglob('*') if p.is_dir()),key=lambda p:len(p.parts),reverse=True): folder.rmdir()
    logs.rmdir()
    (evidence/(label+'.archive.json')).write_text(json.dumps({'head':source['head'],
        'target':'test3','grade':'NATIVE_COLD_BOOT_DIAGNOSTIC_NOT_WHOLE_PHASE_QUALIFICATION',
        'passed':1,'archive':str(archive),'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'owned_local_logs_removed':True,'router_run':summary['router']['run']},indent=2),encoding='utf-8')
    print(label,'one native observation PASS; byte archive verified; owned local logs removed')
