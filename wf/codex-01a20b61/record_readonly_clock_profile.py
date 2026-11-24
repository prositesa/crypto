"""Record the observed development-only read profile, without a product-test claim."""
import json
from pathlib import Path

O=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-phase-join-01a20b61/c314-readonly-clock-profile-v1')
if O.exists():
    raise RuntimeError('Preserve existing probe record')
O.mkdir(parents=True)
d={'status':'OBSERVED_DEVELOPMENT_DEPENDENCY_READ_COMPATIBILITY_GREEN','interpreter':'C:/Python314/python.exe','flags':['-I','-B'],'public_existing_package_directory':'C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages','mechanism':'temporarily append existing public directory to sys.path; ordinary imports; restore original path; do not execute .pth or site.addsitedir','authoritative_observed_tool_chunk':'ed5ac9','observed_stdout':{'development_dependency_read_profile':'GREEN','pydantic':'2.13.5','pydantic_core':'2.46.5','pth_processing':False,'bytecode_writes':False,'product_imports_or_tests':False,'install_ACL_integrity_or_key_changes':False},'imported_third_party_development_packages':['pydantic','pydantic_core','annotated_types','typing_extensions','typing_inspection'],'trader_domain_or_other_product_imported':False,'SSH_or_clock_read_or_native_facts_or_ACCEPTANCE':False,'source_change_or_source0':False,'not_a_raw_product_test_log_archive':True}
(O/'PROBE.json').write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print('Recorded existing successful third-party development read probe; no repeat or product import')
