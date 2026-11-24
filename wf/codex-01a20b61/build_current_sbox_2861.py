"""ONE public stdlib-only bootstrap build; never IMAGE/deploy/runtime approval."""
import base64
import csv
import fnmatch
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

sys.dont_write_bytecode = True
C = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6'
P = C / '.claude/worktrees/p6-phase-join-01a20b61'
W = C / '.claude/worktrees/p6-sbox-build-2861-01a20b61'
V = C / '.cache/integration/p6-default-native-control-01a20b61/v1'
O = V / 'bootstrap-build-2861'
ENV = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
REQ_SHA = 'b682cbea0768ec3af8d69838859b575a77c5e55556e01f7861514def55070b8c'
REF_SHA = 'f54537d946652eecb151e13180a5dc1a5ced38c033fff35973847efc7cab2aeb'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def write(name, data):
    target = O / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as stream:
        stream.write(data)

def dump(name, value):
    write(name, (json.dumps(value, indent=2, sort_keys=True) + '\n').encode())

def git(*args, cwd=W, data=None):
    return subprocess.run(['git', '-c', 'core.autocrlf=false', '-C', str(cwd), *args],
        input=data, check=True, capture_output=True, env=ENV).stdout

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def main():
    resumed_metadata_only = W.exists()
    if O.exists():
        raise RuntimeError('preserve existing output')
    requirements = (V / 'BOOTSTRAP-BUILD-REQUIREMENTS.json').read_bytes()
    references = (V / 'APPROVED-WHEEL-REFERENCES.json').read_bytes()
    if sha(requirements) != REQ_SHA or sha(references) != REF_SHA:
        raise RuntimeError('declared immutable build inputs changed')
    req, refs = json.loads(requirements), json.loads(references)
    if req['head'] != HEAD or refs['head'] != HEAD:
        raise RuntimeError('exact source head required')
    if not resumed_metadata_only:
        git('worktree', 'add', '--detach', '--no-checkout', str(W), HEAD, cwd=C)
        git('read-tree', 'HEAD')
    elif git('rev-parse','HEAD').decode().strip() != HEAD or git('status','--porcelain').strip() not in {b'D .gitignore',b''}:
        raise RuntimeError('only measured metadata-only .gitignore checkout preparation may resume')
    # Original name/OID filters run BEFORE any selected source content is captured.
    gate = load('sbox2861_gate_metadata', P / 'scripts/linux_gate.py')
    gate.ROOT = W
    rows = gate._public_metadata_rows(git('ls-tree', '-r', '--full-tree', '-z', HEAD))
    excluded = frozenset(oid for name, _mode, oid in rows
        if fnmatch.fnmatchcase(name.rsplit('/', 1)[-1].lower(), 'bootstrap*.toml'))
    initial = gate._public_metadata_filter(rows, b'',
        denied_oids=gate._PUBLIC_DENIED_OIDS | excluded)
    safe = {name: (mode, oid) for name, mode, oid in initial}
    tools = {'.gitignore', 'scripts/linux_gate.py', 'scripts/deploy/build_sbox_bootstrap.py'}
    if not tools <= safe.keys():
        raise RuntimeError('initial public tool names refused')
    git('sparse-checkout', 'init', '--no-cone')
    git('sparse-checkout', 'set', '--no-cone', '--stdin', data=(''.join('/'+n+'\n' for n in sorted(tools))).encode())
    git('restore','--worktree','--','.gitignore')
    sealed = gate._public_source_metadata(omit_bootstrap=True)
    if sealed.head != HEAD or git('status', '--porcelain'):
        raise RuntimeError('clean detached source required')
    admitted = {name: (mode, oid) for name, mode, oid in sealed.public}
    source = {}
    def capture(name):
        if name not in admitted:
            raise RuntimeError('nonpublic selected name refused')
        gate._public_source_name(name)
        mode, oid = admitted[name]
        raw = gate._role_git_bytes('cat-file', 'blob', oid)
        if len(raw) > 8*1024*1024 or hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw, usedforsecurity=False).hexdigest() != oid:
            raise RuntimeError('immutable selected blob identity refused')
        source[name] = raw
        return raw
    manifest_name = 'src/trader_safebox/data/MANIFEST.toml'
    document = tomllib.loads(capture(manifest_name).decode())
    names = {row['path'] for row in document['file']} | {manifest_name} | tools | set(req['input_pins'])
    package_names = {name for name in admitted if name.startswith('src/trader_safebox/')}
    if package_names != {n for n in req['input_pins'] if n.startswith('src/trader_safebox/')} or not package_names <= names or len(package_names) != 170:
        raise RuntimeError('complete tracked public package inventory mismatch')
    if len(document['file']) != 342 or len(document['lock']) != 4 or not names <= admitted.keys():
        raise RuntimeError('complete relevant manifest closure refused')
    for name in sorted(names - source.keys()):
        capture(name)
    if gate._public_source_metadata(omit_bootstrap=True) != sealed:
        raise RuntimeError('metadata drift after capture')
    for name, pin in req['input_pins'].items():
        if pin != {'sha256': sha(source[name]), 'size': len(source[name]), 'git_blob': admitted[name][1]}:
            raise RuntimeError('declared package bytes mismatch: '+name)
    if sum(len(source[n]) for n in package_names) != 2421862:
        raise RuntimeError('package byte total mismatch')
    git('sparse-checkout', 'set', '--no-cone', '--stdin', data=(''.join('/'+n+'\n' for n in sorted(names))).encode())
    if git('status', '--porcelain') or gate._public_source_metadata(omit_bootstrap=True) != sealed:
        raise RuntimeError('clean input source drift')
    for name, raw in source.items():
        if (W/name).read_bytes() != raw:
            raise RuntimeError('materialized input byte mismatch')
    builder = load('sbox2861_builder', W/'scripts/deploy/build_sbox_bootstrap.py')
    manifest, closure = builder._release_members(source)
    if len(closure) != 343 or manifest != source[manifest_name]:
        raise RuntimeError('official full manifest validation mismatch')
    O.mkdir(parents=True)
    inventory = {n: {'sha256':sha(raw),'size':len(raw),'git_blob':admitted[n][1], 'mode':admitted[n][0]} for n,raw in sorted(source.items())}
    dump('source-input-inventory.json', {'head':HEAD,'tree':sealed.tree,'selected':inventory,
        'public_package_files':170,'complete_manifest_rows':342,'locks':4,
        'protected_name_and_oid_exclusion_before_capture':True,'protected_selected':0,
        'omitted_bootstrap_metadata_names':sum(fnmatch.fnmatchcase(n.rsplit('/',1)[-1].lower(),'bootstrap*.toml') for n,_,_ in rows)})
    # Exactly ONE invocation of the original pure public distribution API.
    wheel, census = builder.distribution(source)
    write(builder.WHEEL_NAME, wheel)
    write('source.json', census)
    write('safebox.lock', source['deps/locks/safebox.lock'])
    c = json.loads(census)
    if c['source_files'] != 170 or c['source_bytes'] != 2421862:
        raise RuntimeError('official source census mismatch')
    records = {}
    dist = 'trader_safebox_bootstrap-0.dist-info/'
    with zipfile.ZipFile(io.BytesIO(wheel)) as z:
        if z.testzip() is not None or len(z.infolist()) != 174 or len(set(z.namelist())) != 174 or z.namelist() != sorted(z.namelist()):
            raise RuntimeError('wheel member or CRC refusal')
        for name in sorted(package_names):
            if z.read(name.removeprefix('src/')) != source[name]:
                raise RuntimeError('wheel package member changed')
        if z.read(dist+'bootstrap-source.json') != census:
            raise RuntimeError('wheel census mismatch')
        record = list(csv.reader(io.StringIO(z.read(dist+'RECORD').decode())))
        if len(record) != 174 or {row[0] for row in record} != set(z.namelist()):
            raise RuntimeError('wheel RECORD inventory mismatch')
        for name, digest, size in record:
            if name == dist+'RECORD':
                if digest or size:
                    raise RuntimeError('RECORD self-row mismatch')
                continue
            raw = z.read(name)
            if digest != 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode() or size != str(len(raw)):
                raise RuntimeError('wheel RECORD bytes mismatch')
            records[name] = {'sha256':sha(raw),'size':len(raw)}
        for info in z.infolist():
            if info.date_time != (1980,1,1,0,0,0) or info.create_system != 3 or info.external_attr != 0o100444 << 16 or info.compress_type != zipfile.ZIP_STORED:
                raise RuntimeError('deterministic ZipInfo mismatch')
    approved = []
    lock = source['deps/locks/safebox.lock']
    if sha(lock) != refs['safebox_lock_sha256']:
        raise RuntimeError('approved wheel lock mismatch')
    for row in refs['wheels']:
        path = Path(row['path'])
        if path.name != row['name'] or path.is_symlink() or path.is_junction():
            raise RuntimeError('approved wheel path mismatch')
        raw = path.read_bytes()
        if sha(raw) != row['sha256'] or row['sha256'].encode() not in lock:
            raise RuntimeError('approved wheel bytes mismatch')
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.testzip() is not None:
                raise RuntimeError('approved wheel CRC mismatch')
        write('wheels/'+row['name'],raw)
        approved.append({'source':str(path),'artifact':'wheels/'+row['name'],'sha256':sha(raw),'size':len(raw),'reused_without_execution':True})
    dump('wheel-member-proof.json', {'wheel_sha256':sha(wheel),'source_census_sha256':sha(census),
        'members':174,'RECORD_checked':174,'CRC':'GREEN','package_members_byte_matched':170,
        'members_except_RECORD':records,'determinism':'fixed sorted member bytes, names, timestamp, mode, Unix creator and STORE compression; no second build'})
    dump('build-receipt.json', {'status':'PUBLIC_BOOTSTRAP_BUILD_ONLY','source_head':HEAD,'source_tree':sealed.tree,
        'preparation_refusals_retained': ['first --no-checkout sparse initialization retained missing .gitignore; zero build calls; explicit admitted .gitignore restored before full original metadata seal', 'requirements input_pins contains 170 package plus4 producer/lock inputs; incorrect package==all174 equality refused before build; fixed exact package subset plus ALL174 pin checks'] if resumed_metadata_only else [],
        'builder':inventory['scripts/deploy/build_sbox_bootstrap.py'],'metadata_filter':inventory['scripts/linux_gate.py'],
        'distribution_calls':1,'release_distribution_calls':0,'product_execution':0,'tests':0,'native':0,'network':0,
        'manifest_rows_validated_by_original_release_members':342,'package_files':170,'package_bytes':2421862,
        'wheel':builder.WHEEL_NAME,'wheel_sha256':sha(wheel),'census':'source.json','census_sha256':sha(census),
        'safebox_lock_sha256':sha(lock),'approved_wheels':approved,'requirements_sha256':REQ_SHA,'approved_references_sha256':REF_SHA,
        'image_release_deploy_approval':False,'native_default_acceptance':False})
    write('BOOTSTRAP-BUILD-REQUIREMENTS.json',requirements)
    write('APPROVED-WHEEL-REFERENCES.json',references)
    archive = O/'PUBLIC-SOURCE-AND-BUILD.zip'
    files = {'public-source/'+n:raw for n,raw in source.items()}
    files.update({p.relative_to(O).as_posix():p.read_bytes() for p in O.rglob('*') if p.is_file()})
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,raw in sorted(files.items()):
            z.writestr(name,raw)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None or set(z.namelist()) != set(files) or any(z.read(n)!=raw for n,raw in files.items()):
            raise RuntimeError('immutable archive proof failed')
    if gate._public_source_metadata(omit_bootstrap=True) != sealed or git('status','--porcelain') or git('rev-parse','--abbrev-ref','HEAD').strip()!=b'HEAD':
        raise RuntimeError('terminal clean detached source not proved')
    registrations = [Path(line[9:]).resolve() for line in git('worktree','list','--porcelain',cwd=C).decode().splitlines() if line.startswith('worktree ')]
    expected = (C/'.claude/worktrees/p6-sbox-build-2861-01a20b61').resolve()
    if W.resolve()!=expected or W.is_symlink() or W.is_junction() or any(p!=W.resolve() and W.resolve() in p.parents for p in registrations) or list(W.rglob('.git')) != [W/'.git']:
        raise RuntimeError('owned leaf cleanup refused')
    gitdir = Path(git('rev-parse','--absolute-git-dir').decode().strip())
    if (gitdir/'locked').exists() or ((gitdir/'receipt-runs').exists() and any((gitdir/'receipt-runs').iterdir())):
        raise RuntimeError('source lock/run marker preserved')
    git('worktree','remove',str(W),cwd=C)
    if W.exists():
        raise RuntimeError('owned build source remains')
    final = {'status':'BUILD_ONLY_TERMINAL','source_head':HEAD,'distribution_calls':1,
        'wheel_sha256':sha(wheel),'source_census_sha256':sha(census),'archive_sha256':sha(archive.read_bytes()),
        'archive_members_crc_and_bytes_verified':len(files),'owned_detached_build_worktree_removed':True,
        'source_inputs':len(source),'package_files':170,'manifest_rows':342,'approved_wheels':4,
        'image_deploy_native_default_approval':False}
    dump('TERMINAL.json', final)
    print(json.dumps(final), flush=True)

if __name__ == '__main__':
    main()
