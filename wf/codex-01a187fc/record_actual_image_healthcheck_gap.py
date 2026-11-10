from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess
import tarfile

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
def health(path):
    with tarfile.open(path,mode='r:') as archive:
        manifest=json.load(archive.extractfile('manifest.json'))
        raw=archive.extractfile(manifest[0]['Config']).read()
        config=json.loads(raw)
        return {'config_sha256':hashlib.sha256(raw).hexdigest(),'Healthcheck':config.get('config',{}).get('Healthcheck'),'os':config.get('os'),'architecture':config.get('architecture')}
carrier=health(root/'.cache/router/trader-test-0.1.3-arm64.tar')
target=health(root/'.cache/router/trader-vps-0.2.1-si9b-c4cfe124-arm64.tar')
assert carrier['config_sha256']=='f4a9c3f03d727dd705729aacfafead02af33b4f8fa852d17be0f933a43974d47' and carrier['Healthcheck'] is None
assert target['config_sha256']=='8f5f7f7fc2aaea45ecad67b0c07cf071ea19d31a97b96cf80e17b548fe6ee521' and target['Healthcheck']['Test']==['CMD','/usr/local/bin/trader-vps-health']
record={'status':'P_ROS7_CURRENT_TARGET_ADOPTION_UNMEASURED; HOLD_BEFORE_ANY_ROLE_START','carrier':carrier,'target':target,'why':'Actual running carrier has no image Healthcheck, so its blank default-healthcheck-cmd cannot measure whether RouterOS adopts the NEW target image Healthcheck. Target config contains real health dispatcher. No assumption from absent-feature carrier.', 'permitted_preparation':'Existing stage1 file remains create-only/start-on-boot=no. Root staged scope must explicitly require target U1 stopped rows and allowlisted effective/default healthcheck fields before any U2/probe/role start. No initial/final ACK issued yet.', 'required_actual_U1_fields':['id','name','stopped value/type','image-id','default-healthcheck-cmd','healthcheck-cmd','healthcheck-status'],'on_nonempty_role_healthcheck':'HOLD; Root must provide measured governed disposition; no guessed disable/no-op health command/no false healthy status.', 'references':{'actual_U0_projection':'0478c8c80287932e32dc9e1f93f943d81534452893187f91c3bd69d65eebba23','staged01':'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb','stage1':'f4b8ae916c4d503ae03174aba8c679def5112b445cce655159afd69b794fad2f','current_build_record':'e78fb4cacf235403b55eb6645b020740431cc687e5e744bae7bcbaf58b05d22c'},'config_JSON_bytes_parsed_but_Env_fields_not_extracted_or_displayed':True,'no_full_tar_hash_repeat_or_image_execution':True,'no_RSC_product_test_build_transport_or_RouterOS_change':True}
p=base/'ROOT_CURRENT_TARGET_HEALTHCHECK_PREFLIGHT.json'
assert not p.exists()
p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
digest=hashlib.sha256(p.read_bytes()).hexdigest()
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: CurrentimageHCpreflight '+digest+': retainedcarrierconfigSHAf4a9 equalsactualU0image-id andhasNOHealthcheck; targetc4config8f5fHAS CMD/usr/local/bin/trader-vps-health/10s/5s/3. ThuscarrierblankdefaultHCdoesNOTmeasureadoptionofnewtarget. P-ROS7actualtargetHOLD beforeANYU2/probe/roleSTART; no guessedblank/NONE/no-ophealthy workaround. Stage1existing01c76b iscreate-only/start-on-boot=no, but initialstagedRootreviewmustexplicitlybindactualU1stoppedroledefault/effectiveHCfields beforefurtheract. NoACKissued/imagechanges/335orS1replay/transport; staticconfig-onlynewconcernread/noEnvvalues/no fulltarhashorcodeexecution. Actualhealthadoption unresolved, not fake failure/passed.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
s=s.replace('actualSTOPPEDfutureU1. NoACK/transport/window;', 'actualSTOPPED+TARGET_HEALTHCHECKfutureU1 (carrierhadnoimageHC); noACK/transport/window;',1)
assert hf.read_bytes()==raw
hf.write_text(s,encoding='utf-8',newline='\n')
agents=root/'AGENTS.md'
agents.write_text(agents.read_text(encoding='utf-8').rstrip()+'\n\n- A capability observation on an image that lacks the tested feature does not qualify adoption of that feature from a different image. Join actual carrier/config identity to target config; when only created-stopped target rows can measure inherited defaults, require those original U1 fields before any start. Never replace an unmeasured healthcheck with a guessed disable or always-healthy command.\n',encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md','AGENTS.md'],['commit','-m','Bind target healthcheck preflight to actual image configuration'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
print('HEALTHCHECK_PREFLIGHT_SHA256',digest)
