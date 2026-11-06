from pathlib import Path
import ast
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
old=(BASE/'cohort_artifacts_v1.py').read_text(encoding='utf-8')
new=old
start=new.index('"""')
end=new.index('"""',3)+3
new='''"""Build only the current pure SafeBox wheel/census and retain exact ARM4 bytes.

No installation, native execution, image, release or phase approval. The caller
must bind a frozen Git source and obtain independent source review before use.
"""'''+new[end:]
new=new.replace('import csv\n','import ast\nimport builtins\nimport csv\n',1)
a=new.index('WHEELS = {')
b=new.index('\nBOOTSTRAP =',a)
new=new[:a]+'''WHEELS = {
    'cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl': ('58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1', 222328),
    'cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl': ('87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04', 4737859),
    'pycparser-3.0-py3-none-any.whl': ('b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992', 48172),
    'websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl': ('c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af', 226676),
}'''+new[b:]
load_start=new.index('def load(')
load_end=new.index('\ndef safe_name(',load_start)
new=new[:load_start]+'''def load(name, data, label):
    """Compile captured bytes with a stdlib-only import closure; restore registry."""
    tree = ast.parse(data)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None
            imports.add(node.module)
    assert all(value.split('.')[0] in sys.stdlib_module_names for value in imports)
    def closed_import(value, globals=None, locals=None, fromlist=(), level=0):
        if level != 0 or value not in imports:
            raise ImportError('CAPTURED_PRODUCER_IMPORT_REFUSED')
        return builtins.__import__(value, globals, locals, fromlist, level)
    module = ModuleType(name)
    module.__file__ = label
    module.__dict__['__builtins__'] = dict(vars(builtins), __import__=closed_import)
    missing = object()
    previous = sys.modules.get(name, missing)
    sys.modules[name] = module
    try:
        exec(compile(data, label, 'exec'), module.__dict__)
    finally:
        if previous is missing:
            del sys.modules[name]
        else:
            sys.modules[name] = previous
    return module

'''+new[load_end:]
start=new.index("    # Distribution is the actual tracked production packager")
new=new[:start]+'''    helper_pins = {
        'scripts/deploy/build_sbox_bootstrap.py': '2dd0b66cabfdc209d8bb66cc9046b209248c76d24c771c9bde600c5482a6752d',
        'deploy/router/release_manifest.py': '6cda1dd2ead52f852dfda20119e8307bddb205f0b1cdda5cb6bfc227be4d10bb',
    }
    assert all(digest(contents[name]) == pin for name, pin in helper_pins.items())
'''+new[start:]
new=new.replace("    # Native x86 is explicitly outside release_manifest.Target. Do not relabel it\n    # as ARM or alter Target/_compatible_wheel/official context enforcement.\n",'    # Use the existing authoritative ARM compatibility parser, without installation.\n')
new=new.replace("    retained = ROOT / '.cache/p6-full-closure/offline-wheels/x86_64/wheels'", "    retained = ROOT / '.cache/p6-full-closure/image-context-v1/actual-arm-context-7b556-metadata32/safe-box-wheels'")
new=new.replace("    assert {p.name for p in retained.iterdir() if p.is_file()} == set(WHEELS)", "    assert {p.name for p in retained.iterdir() if p.is_file()} == set(WHEELS) | {'safebox.lock'}\n    assert regular(retained / 'safebox.lock', retained) == contents['deps/locks/safebox.lock']\n    target = rm.Target('cp314', 'manylinux_2_41_aarch64')")
new=new.replace("        assert any(tag == 'any' or tag.endswith('_x86_64') for tag in info.platform_tags)", '        rm._compatible_wheel(info, target)')
a=new.index('    packet = {')
b=new.index('    assert all(digest((output',a)
new=new[:a]+'''    input_names = {name for name in contents if name.startswith('src/trader_safebox/')} | set(helper_pins) | {'deps/locks/safebox.lock'}
    packet = {
        'format': 'trader.sbox-role-artifacts.v2',
        'source_head': expected_head,
        'source_zip_sha256': expected_zip_sha256,
        'source_inventory_sha256': expected_inventory_sha256,
        'source_files': len(contents),
        'inputs': {name: digest(contents[name]) for name in sorted(input_names)},
        'target': {'python': target.python, 'platform': target.platform},
        'files': {name: {'sha256': digest(data), 'size': len(data)} for name, data in artifact.items()},
    }
    assert set(packet) == {'format', 'source_head', 'source_zip_sha256', 'source_inventory_sha256', 'source_files', 'inputs', 'target', 'files'}
    assert len(packet['files']) == 7
'''+new[b:]
assert '_x86_64' not in new and 'native-x86' not in new
ast.parse(new)
out=BASE/'cohort_arm_artifacts_v2.py'
assert not out.exists()
out.write_text(new,encoding='utf-8',newline='\n')
record={'status':'CACHE_ONLY_PRODUCER_SOURCE_AWAITS_NONAUTHOR_REVIEW_CURRENT_ROLE_FREEZE_AND_ACTUAL_BUILD',
        'old_source_sha256':hashlib.sha256((BASE/'cohort_artifacts_v1.py').read_bytes()).hexdigest(),
        'producer_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
        'scope':'Actual immutable Git/fullsource verification; captured audited builder/verifier only; ARM4 retained; pure wheel/census only; exact eight-field v2 packet. No current source freeze/build/native/approval yet.'}
(BASE/'ARM_ARTIFACT_PRODUCER_SOURCE_READY.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
