from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
old = B / 'current-kit-1d1d08a8'
new = B / 'root-kit-tagfix-1d1d08a8'
assert not new.exists()
new.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
old_raw = (old / 'render_kit.py').read_bytes()
assert sha(old_raw) == '19226905e00404d91fe85703a711f2509374dfce47a4b876bbd50e268f90e1e5'
record = json.loads((B.parent / 'image-build/IMAGE_BUILD_RECORD.json').read_bytes())
assert record['tag'] == 'trader-vps:0.2.1-si9b-c4cfe124'
text = old_raw.decode('utf-8')
tree = ast.parse(text)
assignment = next(node for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'KIT' for target in node.targets))
line = text.splitlines()[assignment.lineno - 1]
new_line = 'KIT = Path(' + repr(str(new)) + ')'
old_tag = '- Image: `trader-vps:0.2.1-si9b-8e96edfe`'
new_tag = "- Image: `{record['tag']}`"
assert text.count(line) == 1 and text.count(old_tag) == 1
text = text.replace(line, new_line, 1).replace(old_tag, new_tag, 1)
assert text.replace(new_line, line, 1).replace(new_tag, old_tag, 1) == old_raw.decode('utf-8')
def functions(raw):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(raw).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert functions(text) == functions(old_raw)
(new / 'render_kit.py').write_text(text, encoding='utf-8', newline='\n')
shutil.copyfile(old / 'kit_controls.py', new / 'kit_controls.py')
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(new / 'render_kit.py')], cwd=R, capture_output=True)
(B / 'ROOT_TAGFIX_RENDER.stdout.log').write_bytes(run.stdout)
(B / 'ROOT_TAGFIX_RENDER.stderr.log').write_bytes(run.stderr)
assert run.returncode == 0, (run.stdout[-1000:], run.stderr[-1000:])
old_files = {path.name: path.read_bytes() for path in old.iterdir() if path.is_file()}
new_files = {path.name: path.read_bytes() for path in new.iterdir() if path.is_file()}
assert set(old_files) == set(new_files) and len(new_files) == 25
changed = {name for name in old_files if old_files[name] != new_files[name]}
assert changed == {'render_kit.py', 'KIT-SI9-ROUTE-B.md', 'KIT.json', 'KIT-STAGE1.json'}
rsc = [name for name in new_files if name.endswith('.rsc')]
assert len(rsc) == 14 and all(old_files[name] == new_files[name] for name in rsc)
md = new_files['KIT-SI9-ROUTE-B.md'].decode('utf-8')
assert '- Image: `' + record['tag'] + '`' in md and old_tag not in md
kit = json.loads(new_files['KIT.json'])
stage1 = json.loads(new_files['KIT-STAGE1.json'])
assert kit['image_tag'] == stage1['image_tag'] == record['tag']
assert kit['image_sha256'] == '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c'
assert kit['stage1_sha256'] == sha(new_files['KIT-STAGE1.json'])
assert set(stage1['files']) == {'01-setup.rsc'} and stage1['transported_rsc'] == ['01-setup.rsc']
assert kit['phase_closed'] is False and len(kit['verify']) == len(json.loads(old_files['KIT.json'])['verify'])
for name, digest in kit['files'].items():
    assert sha(new_files[name]) == digest
archive = B / 'ROOT_CURRENT_KIT_TAGFIX_1d1d08a8.zip'
assert not archive.exists()
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as output:
    for name in sorted(new_files):
        output.writestr(name, new_files[name])
with zipfile.ZipFile(archive) as check:
    assert sorted(check.namelist()) == sorted(new_files)
    assert all(check.read(name) == raw for name, raw in new_files.items())
proof = {'status': 'DOC_IMAGE_TAG_01_CLOSED_SOURCE_ONLY_DRAFT_HOLD', 'control_source': '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea', 'built_image_source': record['head'], 'actual_image_tag': record['tag'], 'old_immutable_kit': str(old), 'new_kit': str(new), 'old_renderer_sha256': sha(old_raw), 'new_renderer_sha256': sha(new_files['render_kit.py']), 'whole_renderer_inverse_only_output_path_and_pinned_record_tag_prose': True, 'all16functions_classes_AST_exact': functions(text) == functions(old_raw), 'all14_RSC_raw_exact_old_current_draft': True, 'all_other21files_raw_exact_except': sorted(changed), 'all25files': {name: sha(raw) for name, raw in sorted(new_files.items())}, 'new_archive': str(archive), 'new_archive_sha256': sha(archive.read_bytes()), 'stage1_raw_sha256': sha(new_files['KIT-STAGE1.json']), 'final_raw_sha256': sha(new_files['KIT.json']), 'stage1_only01_and_final_stage1_raw_binding': True, 'independent_prior_review_reused': '9e4778db976d6c947ca25fd3d4d385660e96dc711a13edc7403cc0863d3520cf', 'current335local_and_native_reused_no_source_RSC_change': True, 'remaining_HOLD': ['Actual U0/U1 fields/APIs/getters/modes/log/carrier', 'Fully rendered stage1 and final Root ACK and actual ACK sizes', 'Actual protected Rootrole window/3case effects/wholecontainer exit/release/final gates/merge/deploy'], 'no_tests_controls_imports_image_build_native_transport_or_RouterOS_act': True}
(B / 'ROOT_DOC_IMAGE_TAG_FIX.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': proof['status'], 'new_archive_sha256': proof['new_archive_sha256'], 'stage1': proof['stage1_raw_sha256'], 'final': proof['final_raw_sha256'], 'proof_sha256': sha((B / 'ROOT_DOC_IMAGE_TAG_FIX.json').read_bytes())}))
