"""Prepared direct actual seven-file statics, without source edits/product imports."""
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
adoption = json.loads((here/'actual-adoption-seven-v18.json').read_text())
pins = adoption['actual_expected969_pins']
paths = list(adoption['adopted_paths'])
assert len(paths) == 7 and len(pins) == 969
assert all(sha(root/name) == digest for name,digest in pins.items())
assert all(sha(Path(name)) == digest for name,digest in adoption['shared_memory_pins'].items())
extras = adoption['ignored_extra_file_pins_hash_only_no_config_content']
assert all(sha(root/name) == digest for name,digest in extras.items())
out = here/'actual-statics-v18'
assert not out.exists()
out.mkdir()
python = str(root/'.venv/Scripts/python.exe')
commands = {
    'ruff-check':[python,'-I','-B','-m','ruff','check','--output-format','json',*paths],
    'ruff-format':[python,'-I','-B','-m','ruff','format','--check',*paths],
    'mypy-strict7':[python,'-I','-B','-m','mypy','--strict','--follow-imports=silent','--cache-dir',str(out/'cache'),*paths],
}
rows = []
for label,command in commands.items():
    done = subprocess.run(command,cwd=root,capture_output=True,timeout=300)
    output,errors = out/(label+'.stdout'),out/(label+'.stderr')
    output.write_bytes(done.stdout)
    errors.write_bytes(done.stderr)
    rows.append({'label':label,'command':command,'exit':done.returncode,
        'stdout_sha256':sha(output),'stderr_sha256':sha(errors)})
assert all(sha(root/name) == digest for name,digest in pins.items())
assert all(sha(Path(name)) == digest for name,digest in adoption['shared_memory_pins'].items())
assert all(sha(root/name) == digest for name,digest in extras.items())
receipt = out/'receipt.json'
receipt.write_text(json.dumps({'checks':rows,'adoption_sha256':sha(here/'actual-adoption-seven-v18.json'),
    'actual969_same2_and_hash_only_extra_exact_before_after':True,'source_edits_or_product_imports':False,
    'whole_component_acceptance':False},indent=2)+'\n')
print(json.dumps({'receipt':str(receipt),'sha256':sha(receipt),'exits':[r['exit'] for r in rows]}))
raise SystemExit(int(any(r['exit'] != 0 for r in rows)))
