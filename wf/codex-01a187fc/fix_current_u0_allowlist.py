from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
old = base / 'root-kit-tagfix-1d1d08a8'
new = base / 'root-kit-u0safe-1d1d08a8'
sha = lambda b: hashlib.sha256(b).hexdigest()
raw = (old / 'render_kit.py').read_bytes()
assert sha(raw) == 'c3e434d124881d7c52b36c9508aa60be6031e6d2b9a85e15766c6acef96c7f1a'
text = raw.decode('utf-8')
changes = []
def replace(before, after):
    global text
    assert text.count(before) == 1, before
    text = text.replace(before, after, 1)
    changes.append((before, after))

tree = ast.parse(text)
kit_node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'KIT' for t in n.targets))
replace(text.splitlines()[kit_node.lineno - 1], 'KIT = Path(' + repr(str(new)) + ')')
all_getters = ':foreach c in=[/container/find] do={:put ("id=" . [:tostr $c] . " name=" . [/container/get $c name] . " root=" . [/container/get $c root-dir] . " layers=" . [/container/get $c layer-dir] . " mounts=" . [:tostr [/container/get $c mountlists]])}'
carrier_getters = ':foreach c in=[/container/find where name="trader-test"] do={:put ("id=" . [:tostr $c] . " name=" . [/container/get $c name] . " image-id=" . [/container/get $c image-id] . " root=" . [/container/get $c root-dir] . " layers=" . [/container/get $c layer-dir] . " mounts=" . [:tostr [/container/get $c mountlists]] . " interface=" . [/container/get $c interface] . " start-on-boot=" . [:tostr [/container/get $c start-on-boot]] . " privileged=" . [:tostr [/container/get $c privileged]] . " memory-max=" . [:tostr [/container/get $c memory-max]])}'
replace('    u0.append(cmd)', '    if cmd == "/container/print detail where name=trader-test":\n        cmd = ' + repr(carrier_getters) + '\n    u0.append(cmd)')
replace('    "/container/print detail",', '    ' + repr(all_getters) + ',')
old_line = next(l for l in text.splitlines() if 'the colon ($c, $s or $o), with its own parentheses; e.g.' in l)
replace(old_line, '        ' + repr('the colon ($c, $s or $o), with its own parentheses. Actual U0 status getter is UNSUPPORTED on this router; '))
old_line = next(l for l in text.splitlines() if "'/container/print detail where name=trader-test' supplies the running field only" in l)
replace(old_line, '        ' + repr('actual U0 running=true and inactive stopped=nil are not a STOPPED observation. The positive stopped value MUST come '))
replace('in `/container/print detail` and `/container/mounts/print detail` every container shows ', 'in the allowlisted identity getters and `/container/mounts/print detail` every container shows ')
marker = 'A("### U0: read-only prints (user)")'
replace(marker, marker + '\nA("- Use ONLY the listed allowlisted container getters. Broad container detail emits env-current values and is not part of this U0 successor. Actual U0 state flags and image getter are recorded in ACTUAL_U0_PROJECTION; do not replay completed reads. STOPPED still requires actual U1 roles; empty health status is not success. Log1000 below4096 remains HOLD; no logging setting is changed by this kit.")')
inverse = text
for before, after in reversed(changes):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse.encode('utf-8') == raw
def functions(source):
    return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
assert functions(text) == functions(raw)
if not new.exists():
    new.mkdir()
    (new / 'render_kit.py').write_text(text, encoding='utf-8', newline='\n')
    shutil.copyfile(old / 'kit_controls.py', new / 'kit_controls.py')
    run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(new / 'render_kit.py')], cwd=root, capture_output=True)
    (base / 'ROOT_U0SAFE_RENDER.stdout.log').write_bytes(run.stdout)
    (base / 'ROOT_U0SAFE_RENDER.stderr.log').write_bytes(run.stderr)
    assert run.returncode == 0, run.stderr[-1400:]
else:
    # R1 generated these bytes before its broad guard rejected a safe census.
    assert (new / 'render_kit.py').read_bytes() == text.encode('utf-8')
    assert (new / 'kit_controls.py').read_bytes() == (old / 'kit_controls.py').read_bytes()
before_files = {p.name: p.read_bytes() for p in old.iterdir() if p.is_file()}
after_files = {p.name: p.read_bytes() for p in new.iterdir() if p.is_file()}
assert before_files.keys() == after_files.keys() and len(after_files) == 25
changed = {n for n in before_files if before_files[n] != after_files[n]}
assert changed == {'render_kit.py', 'KIT-SI9-ROUTE-B.md', 'U0-read-only.txt', 'KIT.json', 'KIT-STAGE1.json'}
rsc = [n for n in after_files if n.endswith('.rsc')]
assert len(rsc) == 14 and all(before_files[n] == after_files[n] for n in rsc)
u0 = after_files['U0-read-only.txt'].decode('utf-8').splitlines()
assert not any('/container/print detail' in line or '/container print detail' in line or 'env-current' in line for line in u0)
assert '/container/print where name~"si9b"' in u0
assert carrier_getters in u0 and all_getters in u0
kit = json.loads(after_files['KIT.json'])
stage1 = json.loads(after_files['KIT-STAGE1.json'])
assert kit['phase_closed'] is False and kit['log_min_lines'] == 4096
assert kit['stage1_sha256'] == sha(after_files['KIT-STAGE1.json'])
assert set(stage1['files']) == {'01-setup.rsc'} and stage1['transported_rsc'] == ['01-setup.rsc']
for name, expected in kit['files'].items():
    assert sha(after_files[name]) == expected
archive = base / 'ROOT_CURRENT_KIT_U0SAFE_1d1d08a8.zip'
assert not archive.exists()
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
    for name in sorted(after_files):
        z.writestr(name, after_files[name])
with zipfile.ZipFile(archive) as z:
    assert set(z.namelist()) == set(after_files)
    assert all(z.read(n) == b for n,b in after_files.items())
proof = {'status': 'U0_ALLOWLIST_CORRECTED_SOURCE_ONLY_DRAFT_HOLD', 'actual_U0_projection_sha256': '0478c8c80287932e32dc9e1f93f943d81534452893187f91c3bd69d65eebba23', 'old': str(old), 'new': str(new), 'source': '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea', 'whole_renderer_inverse_only_declared_output_U0_docs': True, 'functions_classes_AST_exact': True, 'all14_RSC_raw_exact': True, 'other20files_raw_exact': True, 'changed': sorted(changed), 'files': {n: sha(b) for n,b in sorted(after_files.items())}, 'zip_sha256': sha(archive.read_bytes()), 'final_sha256': sha(after_files['KIT.json']), 'stage1_sha256': sha(after_files['KIT-STAGE1.json']), 'stage1_only01_final_stage1_bound': True, 'no_repeated335_tests_or_build': True, 'no_replay_actual_user_U0': True, 'no_ACK_or_RouterOS_effect': True, 'pending': ['Measured state predicate binding and genuine stopped U1', 'Log4096 floor current1000 HOLD; explicit user amendment pending', 'Actual U1 IDs/modes/roles', 'Root staged ACK, transport, protected role window and actual role acceptance']}
p = base / 'ROOT_U0_ALLOWLIST_FIX.json'
assert not p.exists()
p.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': sha(p.read_bytes()), 'zip_sha256': proof['zip_sha256'], 'final_sha256': proof['final_sha256'], 'stage1_sha256': proof['stage1_sha256']}))
