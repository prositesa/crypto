"""Read-only source binding of PR10's old foundation to accepted main; no tests."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/continuation-20261024'
HERE=BASE/'kr6-foundation/final-source-binding'
WT=ROOT/'.claude/worktrees/codex-kr6-public-foundation'
ARCHIVE=BASE/'linux-archives/KR6-FOUNDATION-INTEGRATED'
HEAD='b3dd4a80aba49f4da64a8138f1d7149b4fb779fa'
MAIN='bcdf167c247d69bc2fe3efba9015a9eb42b021dc'
commands=[]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def ref(path):
    return {'path':str(path),'sha256':sha(path.read_bytes())}

def git(*args):
    command=['git','--no-optional-locks','-c','core.fsmonitor=false','-C',str(WT),*args]
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
    commands.append({'argv':command,'exit_code':result.returncode,'stdout_sha256':sha(result.stdout),
                     'stderr':result.stderr.decode('utf-8',errors='replace')})
    if result.returncode:
        raise RuntimeError('read-only git failed: '+str(command))
    return result.stdout

integration_path=BASE/'kr6-foundation/accepted-main-integration/receipt.json'
integration=load(integration_path)
assert integration['head']==HEAD and integration['accepted_main']==MAIN
own=integration['own_pins']
assert len(own)==12
old_review=load(BASE/'kr6-foundation/independent-review.json')
old_preservation=load(BASE/'kr6-foundation/independent-preservation-review.json')
native_manifest_path=BASE/'linux-archives/KR6-FOUNDATION/manifest.json'
native_manifest=load(native_manifest_path)
native_result_path=BASE/'linux-archives/KR6-FOUNDATION/result.json'
native_result=load(native_result_path)
assert native_manifest['head']=='5ad6572d25bff3a2b1d291dba1576bd8de5194b7'
assert native_result['exit']==0 and native_result['unchanged'] is True
assert not old_review['issues'] and not old_preservation['issues']
manifest_path=ARCHIVE/'manifest.json'
manifest=load(manifest_path)
assert manifest['head']==HEAD
assert manifest['archive_sha256']=='43126c43ecd87dbb7d28249557bdf954b3bf62ff2243bb5fe6262bcce15aa6f3'
assert sha((ARCHIVE/'source.zip').read_bytes())==manifest['archive_sha256']

actual_head=git('rev-parse','HEAD').decode().strip()
assert actual_head==HEAD
parents=git('rev-list','--parents','-n','1',HEAD).decode().strip().split()
assert parents[0]==HEAD and MAIN in parents[1:] and integration['before'] in parents[1:]
git('merge-base','--is-ancestor',MAIN,HEAD)
changes=[row.split('\t') for row in git('diff','--name-status',MAIN,HEAD).decode().splitlines()]
assert {row[-1] for row in changes}==set(own)|{'docs/HANDOFF.md'}
assert all(row[0]=='A' for row in changes if row[-1]!='docs/HANDOFF.md')
assert [row[0] for row in changes if row[-1]=='docs/HANDOFF.md']==['M']

verified={}
with zipfile.ZipFile(ARCHIVE/'source.zip') as archive:
    entries=[name for name in archive.namelist() if not name.endswith('/')]
    assert len(entries)==len(set(entries))==len(manifest['files'])
    assert set(entries)==set(manifest['files'])
    bad_zip=[]
    bad_source=[]
    for name,expected in manifest['files'].items():
        if sha(archive.read(name))!=expected:
            bad_zip.append(name)
        if sha((ARCHIVE/'source'/name).read_bytes())!=expected:
            bad_source.append(name)
    assert not bad_zip and not bad_source
    for name,expected in own.items():
        head_bytes=git('show',HEAD+':'+name)
        previous=git('show',integration['before']+':'+name)
        archive_bytes=archive.read(name)
        work_bytes=(WT/name).read_bytes()
        physical=(ARCHIVE/'source'/name).read_bytes()
        assert len({sha(value) for value in (head_bytes,previous,archive_bytes,work_bytes,physical)})==1
        assert sha(head_bytes)==expected==native_manifest['files'][name]
        if name in old_review['files_sha256']:
            assert old_review['files_sha256'][name]==expected
        else:
            assert name=='tests/unit/adapters/kraken/data/.gitattributes'
            assert old_preservation['committed_local_attribute']['git_blob_sha256']==expected
        verified[name]={'sha256':expected,'bytes':len(head_bytes),'native_before_head_archive_source_work_exact':True}

fixtures=load(BASE/'kr6-foundation/fixture-manifest.json')
fixture_binding={}
for name,meta in fixtures.items():
    rel='tests/unit/adapters/kraken/data/'+name
    original=Path(meta['source']).read_bytes()
    blob=git('show',HEAD+':'+rel)
    assert original==blob
    assert sha(blob)==meta['sha256']==own[rel]
    assert len(blob)==meta['bytes']
    fixture_binding[rel]={'sha256':sha(blob),'bytes':len(blob),'crlf_pairs':blob.count(b'\r\n'),
                          'original_captured_cache_bytes_exact':True,'trimmed':meta['trimmed']}
attribute=git('show',HEAD+':tests/unit/adapters/kraken/data/.gitattributes').decode('utf-8')
rules=[line for line in attribute.splitlines() if line.strip() and not line.lstrip().startswith('#')]
assert rules==[name+' -text' for name in fixtures]
attributes=git('check-attr','--source='+HEAD,'text','--',*fixture_binding).decode().splitlines()
assert len(attributes)==5 and all(row.endswith(': text: unset') for row in attributes)

direct_dependencies=[
    'src/trader_domain/outcomes.py','src/trader_domain/clock.py',
    'src/trader/__init__.py','src/trader/adapters/__init__.py','src/trader/adapters/kraken/__init__.py',
    'src/trader_domain/__init__.py','tests/conftest.py','pyproject.toml','requirements.lock',
]
dependency_binding={name:{'old_native':native_manifest['files'].get(name),
                          'integrated':manifest['files'].get(name),
                          'byte_exact':native_manifest['files'].get(name)==manifest['files'].get(name)}
                    for name in direct_dependencies}
changed_dependencies=[name for name,row in dependency_binding.items() if not row['byte_exact']]

receipt={
 'status':'PR10_ACCEPTED_MAIN_SOURCE_BINDING_CLOSED_CONDITIONAL_ON_OFFICIAL_GATE',
 'reviewer':'/root/mv14c_review','issues':[],
 'scope':'Source binding only; existing semantic/XML117 and K6-5 reviews reused, not repeated.',
 'head':HEAD,'accepted_main':MAIN,'ordinary_merge_parents':parents[1:],
 'current_diff_vs_accepted_main':changes,'exact12_plus_HANDOFF_only':True,
 'own_foundation_binding':verified,
 'archive':{'manifest':ref(manifest_path),'zip_sha256':manifest['archive_sha256'],
            'source_files':len(manifest['files']),'all_zip_and_physical_manifest_files_exact':True,
            'head_matches':True,'own12_raw_blobs_match_native117_before_merge_current_head_and_worktree':True},
 'fixture_binding':fixture_binding,'fixture_byte_total':sum(row['bytes'] for row in fixture_binding.values()),
 'scoped_five_only_text_unset_attribute':True,'attribute_stdout':attributes,
 'direct_dependency_binding':dependency_binding,'changed_direct_dependencies':changed_dependencies,
 'retained_evidence':{
    'semantic_source_XML_union':ref(BASE/'kr6-foundation/independent-review.json'),
    'fixture_raw_byte_preservation':ref(BASE/'kr6-foundation/independent-preservation-review.json'),
    'integration_preparation_f943':ref(BASE/'kr6-foundation/pr10-integration-preparation/receipt.json'),
    'actual_native117_manifest':ref(native_manifest_path),'actual_native117_result':ref(native_result_path),
    'actual_K6_5':ref(BASE/'kr6-foundation/K6-5/receipt.json'),
    'accepted_main_integration':ref(integration_path),
 },
 'qualification':{
    'source_issues':[], 'own_source_oracle_semantics_unchanged':True,
    'old_native117_stays_old_source_proof':True,
    'new_merge_gate_is_required':True,
    'official_gate':'KR6-FOUNDATION-FINAL/session18911; owned by ROOT/KR4; not polled by this audit',
    'gate_result_at_review':'NOT_READ_NOT_ASSUMED',
    'eligible_for_foundation_only_after_actual_official_gate_and_root_final_requirements':True,
    'no_full_KR6_runtime_or_KR9_registry_acceptance':True,
    'full_runtime_registry_not_new_foundation_blocker':True,
 },
 'new_test_imports_runs_mutants_or_gates':0,'source_Git_docs_test_writes':0,
 'readonly_git_commands':commands,
}
HERE.mkdir(parents=True,exist_ok=True)
out=HERE/'mv14-source-binding-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out.read_bytes()),'files':len(manifest['files']),
                  'own_paths':len(own),'fixture_bytes':receipt['fixture_byte_total'],
                  'changed_direct_dependencies':changed_dependencies,'issues':[]},indent=2))
