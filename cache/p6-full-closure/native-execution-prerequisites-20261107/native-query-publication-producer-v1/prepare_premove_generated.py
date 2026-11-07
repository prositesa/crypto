import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

q = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\hist227\\query-h1')
q.mkdir(exist_ok=False)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
subprocess.run(['git', 'archive', '--format=zip', '--output=' + str(q / 'current.zip'), head], check=True)
oids = {}
for row in subprocess.check_output(['git', 'ls-tree', '-r', '-z', head]).split(b'\0'):
    if row:
        meta, p = row.split(b'\t')
        mode, kind, oid = meta.decode().split()
        assert kind == 'blob' and mode in ('100644', '100755')
        oids[p.decode()] = oid
with zipfile.ZipFile(q / 'current.zip') as z:
    manifest = {p: hashlib.sha256(z.read(p)).hexdigest() for p in oids}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
f = dict(head=head, source_zip_sha256=sha(q / 'current.zip'), git_blob_oids=oids, manifest=manifest)
(q / 'CURRENT_FREEZE.json').write_text(json.dumps(f, indent=2) + '\n', encoding='utf-8')
s = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/raf49/run_failed_once.py').read_text(encoding='utf-8')
a, b = s.index('W = Path('), s.index('\ndef sha')
header = '\n'.join([
    'W = Path(' + repr(str(Path.cwd())) + ')',
    'OUTER = ' + repr(head),
    "IMAGE = 'trader-linux-test:c4c2f8cdce5c'",
    "IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'",
    'INPUTS = ' + repr({'remedy': ('CURRENT_FREEZE.json', sha(q / 'CURRENT_FREEZE.json'), 'current.zip', f['source_zip_sha256'], head)}),
    "REMEDY_SELECTORS = ('tests/hardening',)",
    "STAGES = (('remedy','h','P5-QUERY-PREMOVE-D6DC-H1H5-X86',REMEDY_SELECTORS,None),)",
]) + '\n'
s = s[:a] + header + s[b:]
a, b = s.index('def selectors_preflight('), s.index('\ndef run_stage')
s = s[:a] + '''def selectors_preflight(archive, selectors, expected):
    assert selectors == ('tests/hardening',) and expected is None
    with zipfile.ZipFile(archive) as z:
        files=[p for p in z.namelist() if p.startswith('tests/hardening/') and Path(p).name.startswith('test_') and p.endswith('.py')]
        assert len(files)==34, len(files)
        for p in files:
            tree=ast.parse(z.read(p).decode('utf-8'))
            for n in ast.walk(tree):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
                    names=ast.literal_eval(n.args[0]); names=names.split(',') if isinstance(names,str) else names
                    assert 'request' not in [x.strip() for x in names]
''' + s[b:]
s = s.replace("outcomes == {'passed': expected}", "set(outcomes) == {'passed'} and outcomes['passed'] > 0")
compile(s, 'caller', 'exec')
(q / 'run_hardening_once.py').write_text(s, encoding='utf-8')
print(head, len(manifest), f['source_zip_sha256'])
