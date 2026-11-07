from pathlib import Path
import hashlib
import json

q=Path(__file__).resolve().parent
original=(q/'run_native27.py').read_text(encoding='utf-8')
replacements={
 "FROZEN=Q/'frozen-1413'":"FROZEN=Q/'frozen-25d3'",
 "HEAD='1413a9ee3a0fccd0b281d3901e6826c0bcb50a2b'":"HEAD='25d3c0027dd8cb5a1088960f42a336d6315e3a43'",
 "LABEL='P6-IMPORT-PROC-1413-A'":"LABEL='P6-IMPORT-PROC-DATA26-25D3-A'",
 "SELECTOR='tests/unit/deploy/test_safebox_proc_metadata.py'":"SELECTORS=(Q/'DATA26_SELECTORS.txt').read_text(encoding='utf-8').splitlines()",
 "'A',SELECTOR]":"'A',*SELECTORS]",
 "'RUN_STARTED.json'":"'DATA26_RUN_STARTED.json'",
 "'NATIVE27_RESULT.json'":"'DATA26_RESULT.json'",
 "'expected_cases':27":"'expected_cases':26",
 "{'passed':27}":"{'passed':26}",
}
source=original
for before,after in replacements.items():
    expected=2 if before in {"'RUN_STARTED.json'", "'expected_cases':27"} else 1
    assert source.count(before)==expected,before
    source=source.replace(before,after)
out=q/'run_data26.py'; assert not out.exists()
out.write_text(source,encoding='utf-8')
proof={'original_runner_sha256':hashlib.sha256((q/'run_native27.py').read_bytes()).hexdigest(),
 'new_runner_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
 'changes':'Only fixed source/frozen/label/selectors/result-file and expected26 bindings; original SDK/guards/monitor/cleanup/result logic unchanged.',
 'old_native_public1_replayed':False,'native_Root_accepted':False}
(q/'DATA26_RUNNER_BINDING.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
