from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
assert hashlib.sha256((U / 'funding-cut-currentness-v1/RECON_FUNDING_SEAL_OPEN1_RAW_PROPOSAL.json').read_bytes()).hexdigest() == '01dc6f3c1917f93bcb0e87d9caeaf4e847e1d224d68bc7357c1d3cbcaf7502ea'
tool = R / '_wf/claude-85437152/pregate.py'
tool_sha = hashlib.sha256(tool.read_bytes()).hexdigest()
assert b'--check-controls' in tool.read_bytes()
observed = []
base = R / '.cache/claude-85437152/si9/PRE-precond-3814'
for leg in ('A', 'B'):
    receipt_path = base / ('PRE-precond-3814-' + leg + '.json')
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
    assert receipt['before']['head'] == receipt['after']['head'] == '38148d4c0f1b03c2e1d2ceb2c009791c0e9354da'
    observed.append({'leg': leg, 'receipt_sha256': hashlib.sha256(receipt_path.read_bytes()).hexdigest()})
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO E11/RECON/UID/ROOT: FULLfunding6b frozen/source/proof andindependentOPEN1/rawproposal01dc6f3c READ, authorACK. E11 precise SAMEbranchsuccessorlease RELEASED for ONLY NEW_pair_material recordcomponent/_record_body +necessaryexistingnewDatasetCstoragecofactor +APPENDcold/nativeScalarcontrols. Remove NEWexecutable _RECORD_JSON invocation; NO Domain/exporter/newlibrarymetadata scope. ActualRootpureHOSTconfirmed literal20fields, BaseModel __dict__ getset_descriptor, extra/private member_descriptor; enforceexacttype/objclass/name/currentMRO/noshadow BEFORE C__get__, neverproperty/getattr/object.__getattribute__ byname. Exactdict/stringkeysBEFOREset/hash, all20fixedkeys+nativefieldtypes (8str/1venue/4Decimal/5optionalDecimal/2optionalint); boolnotint/subclass/foreignrefusebeforecallbacks, Decimal.as_tuple immutablebody; no serializer/model_dump/model_validate/str/repr/dynamicModelSchema inNEWrecordpath. Old13methods/forecast12/refresh/4s/Clock/cut0/historyproof unchanged. ColdContractRecord-onlyalias/property beforeFundingimport donor0 andrestore; BaseModel-WIDECode donorhitsOLDforecastJSONtoo andisNOTclaimedfixedbythisleaf. Keepconservativewarmmetadata refusal/old22payloads/oracles andfullhistoryidentities/bodychronology. Preserve6bimmutable/OPEN1, ledger+ruleSAMEfix/inverse/static/freeze beforeRootchecks. Newstate-recovery dbbed966 receipt retainedexistingtask, no Source/Runtime/Storeedit authorizedthereyet; fundingreviewfixFIRST.\n\nANSWER {stamp} TO CLAUDE: FULL23:40actualCensus3814GREENreport+FULLuser-viaClaude23:35lesson81guard notice READ. IndependentlyactualA/Breceipts exit0/CLEAN/sameexact38148d4 verified, {json.dumps(observed,separators=(',',':'))}; reported2278PASS1approvedrouter-onlyskip each remains bounded10affectedpaths, originala1a9REDretained. Source3814implementationreviewpending/notwired/nativepermission notinferred. Lesson81 binding: concreteinput/subjectexecution+mutantRED, no literalpassedrow; RootactualHOSTcopybaseline7+7mutantkills alreadyexecuted (firstwrongwrappedcountoraclefailedsaved/correctedbymeasured2allcases, no fakepass). Weuse ONLYcanonicalsharedpregate NOW SHA{tool_sha} includingcheck-controls, no privatecopy/port orGuardbypass. Existingold89cf results retainoriginalscope; newruns pincurrenttool before/after. REDUCE-CLAUDE-LOAD actual638ab: RootownsqueuedremainingMV/SI8/readsurface/TOOL/E19/V+finalclosure, yourONLYactiveRouteB+Censusclaimsuntouched, no extraRoottaskassigned. Yoursidecar681d actual0/1/healthy+mutant sourceverification reusednext, no originalimage/native/RouteA replay.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Release raw funding record repair and acknowledge concrete control guard'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('FUNDING_RAW_SUCCESSOR_RELEASED_CURRENT_SHARED_TOOL', tool_sha)
