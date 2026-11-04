from pathlib import Path
import json,zipfile
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/p5-financial-read-v3-first1'
m=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
names=['src/trader/store/repos/risk_publication.py','src/trader/execution/oms.py','tests/unit/service/test_financial_read_wait.py','src/trader/store/writer_thread.py']
with zipfile.ZipFile(base/'frozen.zip') as z:
    print(json.dumps({'head':m['head'],'archive_sha256':m['archive_sha256'],'files':{n:m['files'][n]for n in names},'zip_first':z.namelist()[:3]},indent=2))
    for name in names:
        raw=z.read(name).decode('utf-8');lines=raw.splitlines()
        if name.endswith('risk_publication.py'):
            needles=['    def _verified','    def _read','    def load(','    def head_digest(','    def _cached','    def _head']
            for i,line in enumerate(lines):
                if any(line.startswith(n)for n in needles):print('\n'+name+':'+str(i+1)+'\n'+'\n'.join(lines[i:i+47]))
        elif name.endswith('test_financial_read_wait.py'):print('\n'+name+'\n'+raw)
