"""Mechanical workflow-only controls against retained real shared receipts."""
import json
from pathlib import Path
import runpy

root=Path(__file__).resolve().parents[2]
api=runpy.run_path(str(root/'.cache/p5-closure-20261123/public_release_receipts.py'),run_name='public_deploy_workflow_controls')
check=api['qualification']
head='a755ef69c38724dd1af53935d1f8ba356a7eb7e3'
good='.cache/integration/qualifications/QUAL-DATA-a755-X86-A/result.json'
assert check(good,head)==('x86','A')
controls={'retained_real_qualifying_A':'GREEN'}
for name,path,source,expected in [
    ('real_native_RED','.cache/integration/qualifications/QUAL-DATA-257c-NATIVE-B/result.json','257cc9513e5637335d938a40409652c27df01e9d','not GREEN'),
    ('diagnostic_is_not_qualification','.cache/integration/diagnostics/DIAG-DATA-DERIBIT-REVIEW-B/diagnostic.json','694906c2922d86698eccf2f2708560635941b388','only shared full qualification'),
    ('wrong_source',good,'0'*40,'source/scope differs'),
]:
    try:
        check(path,source)
    except RuntimeError as exc:
        assert expected in str(exc),(name,str(exc))
        controls[name]='REFUSED_EXPECTED'
    else:
        raise AssertionError(name+' was incorrectly accepted')
path=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/public-market-20261124/deploy-receipt-workflow-controls.json')
assert not path.exists()
path.write_text(json.dumps({'grade':'WORKFLOW_ONLY_NO_PRODUCT_IMPORTS_OR_TEST_REPLAY','controls':controls},indent=2),encoding='utf-8')
print(json.dumps(controls))
