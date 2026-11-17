"""Offline build measurement in native Linux only. No provider program is executed."""
import hashlib
import json
import subprocess
from pathlib import Path

OUT = Path('/p8-out')
PY = '/opt/venv/bin/python'
P8 = Path('/p8-input')
AGY = Path('/agy-input')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def run(args, name):
    result = subprocess.run([PY, '-I', *args], capture_output=True, text=True, encoding='utf-8', check=False)
    (OUT/(name+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
    result.check_returncode()
    record=json.loads(result.stdout)
    (OUT/(name+'.json')).write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    return record


def main():
    assert not (OUT/'RESULT.json').exists()
    items=[]
    jobs=[('agy',['scripts/deploy/build_cli_bundle.py','--manifest',str(AGY/'linux_arm64.vendor-manifest.json'),'--artifact',str(AGY/'agy-1.4.10-linux-arm64.vendor.tar.gz')],['scripts/deploy/verify_agy_bundle.py'])]
    for provider,folder,file in [('kimi_cli','kimi-code-2.1.1','kimi-code-linux-arm64.tar.gz'),('codex_cli','codex-0.162.1','codex-aarch64-unknown-linux-musl.tar.gz'),('copilot_cli','copilot-1.0.95','copilot-linux-arm64.tar.gz')]:
        jobs.append((provider,['scripts/deploy/build_pinned_cli_bundle.py','--provider',provider,'--artifact',str(P8/folder/file)],['scripts/deploy/verify_pinned_cli_bundle.py']))
    jobs.append(('grok',['scripts/deploy/build_grok_bundle.py','--wrapper',str(P8/'grok-1.0.52/grok-1.0.52.tgz'),'--platform',str(P8/'grok-1.0.52/grok-linux-arm64-1.0.52.tgz')],['scripts/deploy/verify_grok_bundle.py']))
    jobs.append(('llama',['scripts/deploy/build_ollama_model_bundle.py','--model','llama3.2:3b','--manifest',str(P8/'llama3.2-3b/manifest.json'),'--blobs-dir',str(P8/'llama3.2-3b/blobs')],['scripts/deploy/verify_ollama_model_bundle.py']))
    for name, command, verifier in jobs:
        paths=[OUT/(name+'-'+str(i)+'.tar.gz') for i in (1,2)]
        first=run([*command,'--output',str(paths[0])],name+'-build1')
        second=run([*command,'--output',str(paths[1])],name+'-build2')
        assert first==second, name
        hashes=[digest(p) for p in paths]
        assert hashes[0]==hashes[1],name
        verified=run([*verifier,'--bundle',str(paths[0])],name+'-verify')
        assert verified['executed'] is False and verified['installed'] is False
        item={'name':name,'bundle_sha256':hashes[0],'bytes':paths[0].stat().st_size,'build':first,'verify':verified}
        items.append(item)
        (OUT/'PROGRESS.json').write_text(json.dumps(items,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({'name':name,'status':'DOUBLE_BUILD_AND_VERIFY','sha256':hashes[0]}),flush=True)
    (OUT/'RESULT.json').write_text(json.dumps({'status':'PASS','items':items,'provider_executed':False,'installed':False},indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
