"""Install exact claimed workflow bytes atomically, then prepare actual-path controls."""
from pathlib import Path
import hashlib,json,os,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');P=C/'.cache/integration/p6-pregate-hook-preparation-01a20b61';O=C/'.cache/integration/p6-pregate-hook-installation-01a20b61/v1';W=C/'_wf/claude-85437152';T=W/'pregate.py';M=W/'strict_projection_guard.py'
old='e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628';new='ec2cb102b49e831368143205541d6f4eb1e7cb9f0e9287754455fd14f15b9408';mod='88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert not O.exists() and sha(T.read_bytes())==old and not M.exists()
assert sha((P/'DELIVERY.json').read_bytes())=='79716092425783b4f6616be4fe27c63aee40056332f829c8da7011e9f010d623'
tool=(P/'pregate.py').read_bytes();module=(P/'strict_projection_guard.py').read_bytes();assert sha(tool)==new and sha(module)==mod
O.mkdir(parents=True);(O/'pregate-before.py').write_bytes(T.read_bytes())
for target,data in ((M,module),(T,tool)):
    temporary=target.with_name(target.name+'.p6-01a20b61.pending')
    assert not temporary.exists()
    temporary.write_bytes(data);assert temporary.read_bytes()==data
    if target==T:assert sha(T.read_bytes())==old
    else:assert not target.exists()
    os.replace(temporary,target);assert target.read_bytes()==data
(O/'pregate-installed.py').write_bytes(T.read_bytes());(O/'strict_projection_guard-installed.py').write_bytes(M.read_bytes())
s=(P/'check_hook_controls.py').read_text(encoding='utf-8')
replacements={
"SOURCE = (HERE / 'pregate.py').read_bytes()":"SOURCE = LIVE.read_bytes()",
"env = {'__file__': str(HERE / 'pregate.py'),":"env = {'__file__': str(LIVE),",
"check('actual-shared-tool-byte-held', LIVE.read_bytes() == BEFORE)":"check('actual-installed-tool-matches-reviewed-candidate', LIVE.read_bytes() == SOURCE and hashlib.sha256(SOURCE).hexdigest() == '"+new+"')",
"'CACHE_HOOK_TEXT_AST_CONTROLS_GREEN_NOT_ADOPTED'":"'ACTUAL_INSTALLED_HOOK_TEXT_AST_CONTROLS_GREEN'",
"'actual_shared_tool_untouched': True":"'actual_installed_tool_byte_bound': True",
}
for a,b in replacements.items():
    assert s.count(a)==1
    s=s.replace(a,b,1)
(O/'check_actual_hook_controls.py').write_bytes(s.encode())
s=(P/'check_existing_c13.py').read_text(encoding='utf-8');a='TOOL = Path(__file__).resolve().with_name("pregate.py")';assert s.count(a)==1;s=s.replace(a,'TOOL = Path("C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py")',1)
(O/'C13').mkdir();(O/'check_actual_c13.py').write_bytes(s.encode())
record={'status':'ACTUAL_INSTALLED_CONTROLS_AND_SAME_REVIEW_PENDING','claim_main':'7b31d44a380a4457b028f511b6061f90c306878d','claim_sync':{'session':75259,'terminal':True,'exit':1,'result':'LOCK_HELD','lock_preserved':True},'ownership':'P5 main1d7 explicitly confirms P6 owns and no P5 edit; Root reconciled retake7b31','before_sha256':old,'tool_sha256':new,'module_sha256':mod,'atomic_module_then_tool':True,'actual_control_binding_changes_only':['C27 SOURCE reads actual installed tool, __file__ points actual siblingmodule','C27 former CACHE-untouched invariant becomes exact actualinstalled candidate binding; all26 behavioral/AST controls held','C13 only TOOL path relocated; exact13 original predicates/Git inputs unchanged'],'module63_reused':{'module_input_sha256':mod,'original_selftest_sha256':'c581a69c34781ee21f676c9851e98a715536053976faf270d2a45c067ada8e91','reason':'Same exact88 module bytes/P5 reviewed63 textcontrols unchanged; actual loader/C27 separately tested'},'product_tests_native_ssh_full_pregate':False}
(O/'INSTALLATION.json').write_bytes((json.dumps(record,sort_keys=True,indent=2)+'\n').encode());print(json.dumps(record))
