from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
e=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1/review-remedy-v1'
result=e/'DIAG-S9-CAPTURE-F82-X86-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(result.read_bytes()).hexdigest()=='331aa3d625a9263103625e1737748e1234f5b18b771718910f329c9af609944d'
actual=json.loads(result.read_bytes())
assert actual['outcomes']=={'passed':9} and actual['included_RAW_and_all_metadata_before_after_exact']
error=e/'DIAG-S9-CAPTURE-F82-X86-A/ARCHIVE_LONGPATH_R1.json'
assert not error.exists()
error.write_text(json.dumps({'error':'FileNotFoundError at archival copy ROOT_OUTER_RESULT.json, absolute target264 characters; actual test already terminal9PASS. Never empty/complete archive claim on failure.','recovery':'Root preserved old archiver source, used extended Windows IO only after canonical path containment checks, rejects symlink/unknown partial entries, resumes only byte-exact already copied files. Existing actual source/result hashes validated again; no test/gate rerun.','old_helper_sha256':hashlib.sha256((root/'_wf/codex-01a187fc/archive_current_bounded_x86_before_longpath.py').read_bytes()).hexdigest(),'new_helper_sha256':hashlib.sha256((root/'_wf/codex-01a187fc/archive_current_bounded_x86.py').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
base=root/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
health=base/'ROOT_CURRENT_TARGET_HEALTHCHECK_PREFLIGHT.json'
old=health.read_bytes()
assert hashlib.sha256(old).hexdigest()=='7c583fa9d5a312dfbf8fa6a471431da5256a20b2b4b44b7995daff227389e760'
(base/'ROOT_CURRENT_TARGET_HEALTHCHECK_PREFLIGHT_R1_METADATA.json').write_bytes(old)
j=json.loads(old)
assert j.pop('no_env_values_read_or_output') is True
j['config_JSON_bytes_parsed_but_Env_fields_not_extracted_or_displayed']=True
j['metadata_correction']='Whole image config JSON bytes were parsed and hashed; original never-read wording7c was too broad and is preserved historically. Only healthcheck/platform/digest fields were extracted or displayed. HC adoption HOLD unchanged.'
health.write_text(json.dumps(j,indent=2)+'\n',encoding='utf-8')
healthsha=hashlib.sha256(health.read_bytes()).hexdigest()
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: f82actualfailed9-only localA TERMINAL9PASS0other/26.1s/CLEAN/public2565RAW+metadata2566held/331aa3d6. Reuseold29PASS2e2/producte5/SourceIR59b;38distinctlocalqualified NOTfresh38. RootarchiveR1 hit264charWindowscopy error AFTERtestterminal, preservedpartial+oldhelper; correctedextendedIO aftercanonicalcontainment/no traversal/symlink, resumesONLYsamebyteexpectedfiles; archive331 nowcomplete/no testreplay. RootRELEASES FIRSTnativeWHOLE38 DIAG-S9-F82-ARM-A OWNrun-s9-f82-arm/official845diagnostic/.3ordinaryqueueFREE/noRolewindow; actualcaseoutcomes next/nofinancialworkerpositive/default/phasegrant. HCpreflightmetadata corrected '+healthsha+': wholeconfigJSON parsed+hashed/Envnotextractedordisplayed, prior7cnever-read wordinghistorical; targetHCadoptionbeforeRoleStart HOLD unchanged. Newdeploymanifest7cd/source018d/55be/static2GREEN/28UNRUN/main06 has2487trackedandNOprotectedNAME (notassertborrowed007); genericRootcapture finite2487 supportadded, no canonicaltoolchange/lockoverride. Newsource review/currentPG/checks next; defaultprod12manifest31f9 held.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
s=s.replace('ONLYfailed9localreleased/protectedUNQUALIFIED.', 'ONLYfailed9actual9PASS331a+old29held; FIRSTnative38released/protectedUNQUALIFIED.',1)
s=s.replace('7c583fa9d5a312dfbf8fa6a471431da5256a20b2b4b44b7995daff227389e760',healthsha)
s=s.replace('staticconfig-onlynewconcernread/noEnvvalues/no fulltarhashorcodeexecution.', 'staticconfigJSONparsed+hashed/onlyHCfieldsreported/no fulltarhashorcodeexecution.',1)
assert hf.read_bytes()==raw
hf.write_text(s,encoding='utf-8',newline='\n')
agents=root/'AGENTS.md'
agents.write_text(agents.read_text(encoding='utf-8').rstrip()+'\n\n- On Windows, an evidence archival target can exceed MAX_PATH even when its parent exists. Validate canonical workspace containment before extended-path IO, reject symlinks/unknown partial entries, and resume only byte-identical expected artifacts. Preserve the failed archive attempt; never rerun an already terminal test to repair copying or treat an unreadable path as an empty/complete inventory.\n',encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md','AGENTS.md'],['commit','-m','Preserve nine recovered controls and release first native operating suite'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
print('CURRENT_HC_PREFLIGHT_SHA256',healthsha)
