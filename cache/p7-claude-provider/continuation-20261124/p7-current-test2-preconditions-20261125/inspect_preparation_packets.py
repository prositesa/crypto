import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/p7-claude-provider/continuation-20261124'
out=Path(__file__).resolve().parent/'PREPARATION_PARENT_INSPECTION.json'
assert not out.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()

def packet(relative,expected_manifest,expected_members,expected_zip=None):
    folder=base/relative
    raw=(folder/'MANIFEST.json').read_bytes()
    actual=sha(raw)
    assert actual==expected_manifest or (len(expected_manifest)==8 and actual.startswith(expected_manifest))
    data=json.loads(raw)
    rows=([{**row,'path':name} for name,row in data['files'].items()]
          if isinstance(data.get('files'),dict) else data['payload'])
    choices=[]
    for path in folder.glob('*.zip'):
        if expected_zip is not None and sha(path.read_bytes())!=expected_zip:continue
        with zipfile.ZipFile(path) as z:
            names=z.namelist()
            if len(names)!=expected_members or len(set(names))!=expected_members:continue
            if not all(row['path'] in names for row in rows):continue
            assert z.testzip() is None
            for row in rows:
                leaf=(folder/row['path']).resolve(strict=True)
                assert leaf.is_relative_to(folder.resolve())
                body=leaf.read_bytes()
                assert sha(body)==row['sha256'] and len(body)==row['bytes']
                assert z.read(row['path'])==body
            if 'MANIFEST.json' in names:assert z.read('MANIFEST.json')==raw
        choices.append(path)
    assert len(choices)==1
    return {'manifest_sha256':actual,'archive_sha256':sha(choices[0].read_bytes()),'CRC_unique_byte_verified_members':expected_members}

audit=packet('privileged-native-current-admission-audit-20261125','6dac558938b92ec4118a1aa4ac4373a5ae9b52eaddde23c8128b76efb692198d',7)
reader_rel='brain-approved-vendor-control/current-cohort-execution-preparation-20261124/r6_current13_admission'
reader=packet(reader_rel,'33ca079058dfa0e1d7393616fc4d0ba4a113165fd581548ef23daac44d7dd73c',16)
sync=packet('sync-lock-diagnosis-20261125','1ae09b1f',17,'8d3e4ab1ee9cec332c7aee0eb9628f9aa829cc0dc028363f16bc8961dc52f5bd')
folder=base/reader_rel
new=ast.parse((folder/'run_approved_native.py').read_bytes())
old_path=folder.parent/'r5-actual-b21-source0-delta-reader/run_approved_native.py'
old_bytes=old_path.read_bytes()
assert sha(old_bytes)=='515676a7d37817ffbc6c909408acc5dcdb451212c3c62776e348aa59194b2fc6'
old=ast.parse(old_bytes)
functions=lambda tree:{node.name:node for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
before,after=functions(old),functions(new)
helpers=('require','digest','read_json','text','pinned','load_tool','native55_prerequisite','x86_leg','delivery','observe')
for name in helpers:assert ast.dump(before[name],include_attributes=False)==ast.dump(after[name],include_attributes=False)
negative=json.loads((folder/'NEGATIVE_UNKNOWN_PROOF.json').read_bytes())
for row in negative['actual_record_negatives']:
    assert sha(Path(row['actual_input']).read_bytes())==row['sha256']
assert [row['result'] for row in negative['actual_record_negatives']]==['NOT_READY','REJECTED_WRONG_CURRENT_HEAD','REJECTED_STATIC_ONLY_NOT_QUALIFICATION']
manifest=json.loads((folder/'MANIFEST.json').read_bytes())
assert manifest['current_positive_Source0_codec_implemented'] is False
assert manifest['current13_changed']==3 and manifest['current13_held']==10
assert manifest['approved_case_only']=='brain-cli-approved-installed'

observation=Path(__file__).resolve().parent/'OBSERVATION.json'
raw=observation.read_bytes()
assert sha(raw)=='ad83324fa9790ac3406053a340d60e38c89142a4a874d3f36cb78e219498cd36'
record=json.loads(raw)
assert record['state']=='RECORDED_PUBLIC_METADATA_ONLY' and record['tool_bytes_held']
assert record['source_head_before']==record['source_head_after']=='a7300bcf79398162ae9bd8bac1044736d1ebcb3c'
assert record['test_or_install_or_deploy_started'] is False and record['acceptance_or_phase_credit'] is False
assert json.loads((observation.parent/'census.canonical.json').read_bytes())==record['census']
assert record['canonical_census_sha256']==sha((observation.parent/'census.canonical.json').read_bytes())
words=record['census']['words']
assert words['container']=='TRADER_TEST' and words['credentials']=='ROOT' and words['groups']=='ROOT_ONLY'
assert words['markers']=='ABSENT'

conflicts=observation.parent/'merge-main-f8c6db5d25'
stages=json.loads((conflicts/'CONFLICT_STAGES.json').read_bytes())
with zipfile.ZipFile(conflicts/'CONFLICT_STAGES.zip') as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==9
    for row in stages['files']:
        body=(conflicts/row['path']).read_bytes()
        assert sha(body)==row['sha256'] and z.read(row['path'])==body
parents=subprocess.check_output(['git','rev-list','--parents','-n','1','9d191a66c1'],cwd=root,text=True).split()
assert len(parents)==3 and parents[1].startswith('99c6039af8') and parents[2].startswith('f8c6db5d25')
result={'format':'p7.independent-preparation.parent-inspection.v1','admission_audit':audit,'R6_reader_preparation':reader,'sync_contention_diagnosis':sync,'R5_driver_held':True,'ten_original_helpers_AST_held':list(helpers),'actual_record_negatives_byte_verified':True,'current_Source0_positive_codec':False,'reader_status':'PREPARED_STATIC_NOT_EXECUTABLE_ADMISSION_UNTIL_REAL_CONTRACT','census_sha256':sha(raw),'census_words':words,'census_metadata_only_no_runtime_or_phase_acceptance':True,'ordinary_merge_commit':parents[0],'both_merge_conflict_histories_archived_preserved':True,'normal_Root_sync_attempts80087_3905_13472_81242':'TERMINAL_LOCK_HELD, no force/kill/break/deletion override','actual_source_qualification_and_user_only_acts_unchanged':True}
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'archive_members':[7,16,17],'positive_Source0_codec':False}))
