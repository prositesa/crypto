from pathlib import Path
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer');ROOT=Path(__file__).parent;Q=ROOT/'financial-edge-controls-v1'
SOURCE='9b3c2fa4ab9f7b42fb6fa22b12d449e2551fade5';GH='C:/Program Files/GitHub CLI/gh.exe'
def run(args):return subprocess.run(args,cwd=W,check=True,capture_output=True).stdout
def git(*args):return run(['git',*args])
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
assert git('rev-parse','HEAD').decode().strip()==SOURCE and not git('status','--porcelain')
pgpath=Q/'PG_FLAT_EDGES_9B3_RECEIPT.json';pg=json.loads(pgpath.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==SOURCE
source=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
before=json.loads(run([GH,'pr','view','149','--repo','prositesa/crypto','--json','headRefOid,isDraft,body']))
assert before['headRefOid']==SOURCE and before['isDraft'];save('PR149_BODY_BEFORE.json',before)
paragraph=('\nAdditional test-only financial edge source9b3c2fa4 adds five UNRUN DATA cases: once-only funding with executed principal retained, independently computed liquidation price/costs, bankruptcy debt with both gap flags, and original outer transaction rollback followed by same-ID retry. All six original allocation functions/eight passed cases and the whole old module AST are exact after removing the four new functions and Fraction import. Every product byte and the genuine-GR1 module remain exact201c02504. Ruff/format/mypy pass and current default static pregate is GREEN168 with unchanged source/tool/inputs. These five have not run natively and are not added to the retained22 pass count. Root dispatches only genuinely affected new cases after the exclusive resource turn; no Source/funding authority or whole-phase credit comes from these synthetic arithmetic controls.\n')
assert 'Additional test-only financial edge source9b3c2fa4' not in before['body']
body=before['body']+paragraph;bodypath=ROOT/'PR149_EDGE_BODY.txt';bodypath.write_bytes(body.encode('utf-8'))
run([GH,'pr','edit','149','--repo','prositesa/crypto','--body-file',str(bodypath)])
after=json.loads(run([GH,'pr','view','149','--repo','prositesa/crypto','--json','headRefOid,isDraft,body']))
assert after['headRefOid']==SOURCE and after['isDraft'] and after['body'].replace('\r\n','\n')==body.replace('\r\n','\n')
hf=W/'docs/HANDOFF.md';text=hf.read_text(encoding='utf-8')
needle='Evidence financial-edge-controls-v1/SOURCE_PROOF.json; currentPGnext then RootONLYnew5 afterresource release, no old8/22/profile31 replay.'
assert text.count(needle)==1
text=text.replace(needle,'Evidence financial-edge-controls-v1/SOURCE_PROOF.json; exactsource9b3 currentDEFAULT PG GREEN168 STATIC/CLEAN/tool+inputs unchanged, printedallowner scope retained. RootONLYnew5 queuedafterresource release/nativeUNRUN, no old8/22/profile31 replay. ThisHF-onlyresultcarrier retains executed9b3source/tests exact; notwholePG/nativeacceptance.')
text=text.replace('wholeoldASTexact/original8held/product0/currentPGnext.', 'wholeoldASTexact/original8held/product0/currentPG9b3GREEN168STATIC/CLEAN/new5nativeUNRUN.')
hf.write_text(text,encoding='utf-8');git('diff','--check');git('add','--','docs/HANDOFF.md');git('commit','-m','Record qualified native flat financial edge scope without native credit')
carrier=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
assert git('diff','--name-only',SOURCE,carrier).decode().splitlines()==['docs/HANDOFF.md']
git('push','origin','codex/p5-native-paper-issuer')
job={'status':'CURRENT_DEFAULT_PG_GREEN_EXACT_SOURCE_NEW5_NATIVE_UNRUN_RESOURCE_HOLD','source':SOURCE,'hf_only_carrier':carrier,'label':'ROOT-FLAT-EDGE5-9B3-ARM','leg':'A','pytest_args':['-x',*[row['selector'] for row in source['selectors']]],'cases':5,'test_sha256':source['test_sha256'],'source_proof_sha256':source['source_proof_sha256'],'pregate_sha256':sha(pgpath.read_bytes()),'all_owner_affected_command':pg['printed_affected_command'],'no_replay':'ONLY4newfunctions/5cases; originalallocation8/bounded22/profile31 neverreplayed','resource':'Root official isolatedsnapshot only afterClaude resource release; genuineGENESIS1 exact201 remainsseparatepriority','limits':'Explicit synthetic DATA arithmetic controls; notnativeSource/funding/actor/performance/phaseauthority'}
save('NATIVE5_PREPARED.json',job)
result={'executed_static_source':SOURCE,'carrier':carrier,'product_and_tests':'EXACT9b3/HFonlycarrier','genuine_genesis_module':'EXACT201','pg_sha256':sha(pgpath.read_bytes()),'job_sha256':sha((Q/'NATIVE5_PREPARED.json').read_bytes()),'pr_body_utf8_sha256':sha(bodypath.read_bytes()),'native':'UNRUN5_NO_UPGRADE_OF_RETAINED22','status':'CLEAN_PUSHED_SOURCE_STATIC_PREPARED'}
save('RESULT_CARRIER.json',result);print(json.dumps(result,indent=2))
