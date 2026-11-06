from pathlib import Path
import ast,hashlib,json,subprocess,difflib
R=Path('C:/Users/NSDAA/CRYPTO');C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
V3=C/'native-driver-v3';V4=C/'native-driver-v4';V4.mkdir()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
oldhead='34f648edbed67523d403e46158f78e0b23d73297';head='3ea896b712dd85d94552e49c88b85d333a2dde3a'
oldzip='dce554195dce385e4d567e881862026e93b76de1388c18e68761d5d4105e9b0d';z='78864abaaea90b96caa67e52bf4c2de82d2c068b7ac7fe63c9e794b4422de0d1'
oldlabel='P6-SBOX-ROLE-FIXTURE-34F648-20261106';newlabel='P6-SBOX-GROUP-FIELD-3EA896-20261106'
oldpacket='packet-34f648-reused-v1';newpacket='packet-3ea896-reused-v1'
bindings={oldhead:head,oldzip:z,oldlabel:newlabel,oldpacket:newpacket,'native-driver-v3/ARTIFACT_REUSE_PROOF.json':'native-driver-v4/ARTIFACT_REUSE_PROOF.json'}
bind=(V3/'bind_reused_packet.py').read_text(encoding='utf-8')
for a,b in bindings.items():assert a in bind;bind=bind.replace(a,b)
(V4/'bind_reused_packet.py').write_text(bind,encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(V4/'bind_reused_packet.py')],cwd=R,check=True)
newpacketpin=sha(C/newpacket/'ARTIFACT_PACKET.json')
archive=R/'.cache/continuation-20261024/linux-archives'/newlabel
mf=sha(archive/'manifest.json')
oldfixture='4b34cc08d1d9acc4c98d8b6e4d3f085b03fcd9588e37f99bd9ccc5425c76eb27'
fixture='f63f9a99d2430badb873ed0bc5cad9a8f992732ffb77ab80e44def66272856ce'
inner=(V3/'installed_role_inner.py').read_text(encoding='utf-8')
changes={oldhead:head,oldfixture:fixture,'0c6ecab5c193b79316ede78f1929c754543b76c0b9051aa9d497083b40292d63':newpacketpin}
for a,b in changes.items():assert a in inner;inner=inner.replace(a,b)
(V4/'installed_role_inner.py').write_text(inner,encoding='utf-8');innerpin=sha(V4/'installed_role_inner.py')
driver=(V3/'run_installed_role_checked.py').read_text(encoding='utf-8')
hostchanges={oldhead:head,oldzip:z,oldlabel:newlabel,oldpacket:newpacket,'native-driver-v3':'native-driver-v4','27561733f8945292b62b5cc9227f3d3112a75d3cc9380b35c660e45c6c3eeb7c':mf,'0c6ecab5c193b79316ede78f1929c754543b76c0b9051aa9d497083b40292d63':newpacketpin,'92afd6332736de9463df466f257882de39885150afe3d350b4b4464040f6771e':innerpin,'P6-SBOX-INSTALLED-34F648-X86-COMPONENT-V3':'P6-SBOX-INSTALLED-3EA896-X86-COMPONENT-V4'}
for a,b in hostchanges.items():assert a in driver;driver=driver.replace(a,b)
(V4/'run_installed_role_checked.py').write_text(driver,encoding='utf-8')
for name,translations in [('bind_reused_packet.py',bindings),('installed_role_inner.py',changes),('run_installed_role_checked.py',hostchanges)]:
    orig=(V3/name).read_text(encoding='utf-8');new=(V4/name).read_text(encoding='utf-8');inverted=new
    for a,b in reversed(list(translations.items())):inverted=inverted.replace(b,a)
    assert ast.dump(ast.parse(orig))==ast.dump(ast.parse(inverted)),name
    (V4/(name+'.patch')).write_text(''.join(difflib.unified_diff(orig.splitlines(True),new.splitlines(True),fromfile='v3/'+name,tofile='v4/'+name)),encoding='utf-8')
packet=json.loads((C/newpacket/'ARTIFACT_PACKET.json').read_text(encoding='utf-8'))
assert packet['head']==head and packet['source_zip_sha256']==z and packet['source_inventory_sha256']==mf
review={'status':'ROOT_SELF_REVIEW_BINDING_ONLY_WHOLE_AST_EXACT_CURRENT_MANUAL_UNRUN','head':head,'source_zip_sha256':z,'manifest_sha256':mf,'packet_sha256':newpacketpin,'source_files':2354,'fixture_sha256':fixture,'scripts':{name:sha(V4/name) for name in ['bind_reused_packet.py','installed_role_inner.py','run_installed_role_checked.py']},'logic':'All3wholeASTexactafterclosedliteralinversefromreviewedV3. OriginalstrictRUN5/native18asserts exceptstrictactualgroupfieldoracle/180s/MAX6/source-image-CIDcleanup remain. Original7artifactbytes and156SB/builder/verifier/lockinputs verifiedidentical, no rebuild/download/retest. ActualGroupfieldUNKNOWN; no authorityfromboundedmetadata.','remaining':'Non-authorintegratedbatchreview beforemerge; currentnativeONLYfailedmanual next, no ARM/IMAGE/factory/init/phaseacceptance.'}
(V4/'SOURCE_READY.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps(review))
