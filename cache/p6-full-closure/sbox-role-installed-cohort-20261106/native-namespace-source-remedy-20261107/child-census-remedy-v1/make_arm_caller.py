from pathlib import Path
import ast
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
TARGET=Q/'native-arm-current-17e86-v1'; TARGET.mkdir(exist_ok=True)
original=ROOT/'.cache/p6-full-closure/native-import-proc-view-20261107/native-arm-current-2a882-v1/run_once.py'
text=original.read_text(encoding='utf-8')
changes={
 'One fixed official native ordinary leg. No Root execution or retry API.':'One fixed official native child-census leg. No Root execution or retry API.',
 "WORK=ROOT/'.claude/worktrees/p6-native-import-proc-view'":"WORK=ROOT/'.claude/worktrees/p6-arm-installed-role'",
 "FROZEN=HERE.parent/'frozen-current-2a882'":"FROZEN=HERE.parent/'frozen-current-17e86'",
 "HEAD='2a882ebfe4d6e3f0e74df437b561975b96563f9f'":"HEAD='17e86d23221752ab2bddcdad597b763c54ec4948'",
 "ZIP='66b3337888ec04f1b021ff226724480daf0f04ea7970219b36fd17af5a1af713'":"ZIP='e7db8a9d825be11211da1d291cef65f84f1fda42e3397064df3b2fb13b813e74'",
 "GATE='4cf03430f40d582f289270ebec281fad7d23b823905416c2f3b9979b29581fd8'":"GATE='4c7931aea59a92c75abce25cd63936500bb6d9e382c1b09064429d70bcb6e765'",
 "REVIEW='9ee6c76d446e2dfc095894073ffbb4be953552c47862d52119470bf6a478d088'":"REVIEW='5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a'",
 "LABEL='P6-IMPORT-PROC-2A882-ARM'":"LABEL='P6-ROLE-CENSUS-17E86-ARM'",
 "SELECTOR='tests/unit/deploy/test_safebox_proc_metadata.py'":"SELECTORS="+repr((Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines()),
 "HERE.parent/'INDEPENDENT_INTEGRATED_SOURCE_AND_DATA_REVIEW_E11.json'":"HERE.parent/'ROOT_CENSUS_SOURCE_REVIEW.json'",
 "t=ast.parse((FROZEN/'source'/SELECTOR).read_text(encoding='utf-8'))":"t=ast.parse((FROZEN/'source'/'tests/unit/scaffold/test_linux_si9_root_control.py').read_text(encoding='utf-8'))",
 "n.name.startswith('test_')":"n.name in {s.split('::')[1] for s in SELECTORS}",
 "len(functions)==10":"len(functions)==5",
 "count==27":"count==9",
 "'wrong full27 count'":"'wrong literal affected9 count'",
 "'selection':SELECTOR":"'selection':SELECTORS",
 "[SELECTOR]":"SELECTORS",
 "'passed':27":"'passed':9",
 "'not strict27PASS'":"'not strict9PASS'",
 "'--',SELECTOR":"'--',*SELECTORS",
 "QUALIFIED_NATIVE_PUBLIC_METADATA_COMPONENT_ONLY":"QUALIFIED_NATIVE_CHILD_CENSUS_COMPONENT_ONLY",
 "native_Root_import_accepted":"native_installed_role_accepted",
}
for old,new in changes.items():
    expected=1
    assert text.count(old)==expected,(old,text.count(old))
    text=text.replace(old,new)
# Only current committed source/projection cardinalities change.
assert text.count('2416')==3 and text.count('2415')==2
text=text.replace('2416','2410').replace('2415','2409')
ast.parse(text)
p=TARGET/'run_once.py'; assert not p.exists(); p.write_bytes(text.encode('utf-8'))
binding={'status':'FIXED_CENSUS_ARM9_CALLER_READY_NO_INVOCATION','head':'17e86d23221752ab2bddcdad597b763c54ec4948','files':2410,'projection':2409,'zip_sha256':'e7db8a9d825be11211da1d291cef65f84f1fda42e3397064df3b2fb13b813e74','caller_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'scope':'ONE original official ordinary legB, five selectors/nine actual cases, no Root installed attempt/phase authority','source_review':'5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a','old_namespaces':'All three old installed namespaces untouched; no deletion/adoption/replay','original_guard_main_unchanged':True}
(TARGET/'SOURCE_READY.json').write_text(json.dumps(binding,indent=2)+'\n',encoding='utf-8')
print(json.dumps(binding),flush=True)
