"""Apply the first locked formatter's exact whitespace suggestions, AST-identically."""
import ast
import hashlib
import json
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
history=HERE/"history/before-format-epoch2"
shutil.copytree(HERE/"candidate",history/"candidate")
shutil.copyfile(HERE/"candidate-pins.json",history/"candidate-pins.json")
changes={
"tests/architecture/test_tripwires.py":[
('    findings = scan_files(scan_host_clock_with_duration_policy, ALL_CODE, exempt=frozenset({CLOCK_MODULE}))',
 '    findings = scan_files(\n        scan_host_clock_with_duration_policy, ALL_CODE, exempt=frozenset({CLOCK_MODULE})\n    )'),
('    assert _render(findings) == []\n\n\n\ndef test_the_native_safebox_duration_exception',
 '    assert _render(findings) == []\n\n\ndef test_the_native_safebox_duration_exception'),
],
"tests/unit/boundary/test_clock_rule.py":[
('    assert [(f.path, f.line, f.rule) for f in findings] == [("src/pkg/mod.py", 4, "CLK-1")]\n\n\n\ndef _native_duration_source',
 '    assert [(f.path, f.line, f.rule) for f in findings] == [("src/pkg/mod.py", 4, "CLK-1")]\n\n\ndef _native_duration_source'),
('    assert rules_of(scan_text(scan_host_clock_with_duration_policy, altered, NATIVE_DURATION_MODULE)) == {"CLK-1"}',
 '    assert rules_of(\n        scan_text(scan_host_clock_with_duration_policy, altered, NATIVE_DURATION_MODULE)\n    ) == {"CLK-1"}'),
('    assert rules_of(scan_text(scan_host_clock_with_duration_policy, "", NATIVE_DURATION_MODULE)) == {"CLK-1"}',
 '    assert rules_of(\n        scan_text(scan_host_clock_with_duration_policy, "", NATIVE_DURATION_MODULE)\n    ) == {"CLK-1"}'),
],
"tests/safebox/test_duration.py":[
('    with pytest.raises(ValueError, match=r"^vault duration must be native nanoseconds within five seconds$"):',
 '    with pytest.raises(\n        ValueError, match=r"^vault duration must be native nanoseconds within five seconds$"\n    ):'),
('@pytest.mark.parametrize("original", [OSError("wait-fault"), KeyboardInterrupt("wait-control"), SystemExit("wait-exit")])',
 '@pytest.mark.parametrize(\n    "original", [OSError("wait-fault"), KeyboardInterrupt("wait-control"), SystemExit("wait-exit")]\n)'),
],
}
proof=[]
for relative,replacements in changes.items():
    path=HERE/"candidate"/relative
    raw=path.read_bytes();text=raw.decode("utf-8")
    new=text
    for before,after in replacements:
        assert before in new,(relative,before)
        new=new.replace(before,after)
    assert ast.dump(ast.parse(text),include_attributes=False)==ast.dump(ast.parse(new),include_attributes=False)
    path.write_bytes(new.encode("utf-8"))
    proof.append({"path":relative,"old_sha256":hashlib.sha256(raw).hexdigest(),"new_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"wholeAST_exact":True})
pins={p:hashlib.sha256((HERE/"candidate"/p).read_bytes()).hexdigest() for p in json.loads((HERE/"candidate-pins.json").read_bytes())}
(HERE/"candidate-pins.json").write_bytes((json.dumps(pins,indent=2)+"\n").encode())
(history/"proof.json").write_bytes((json.dumps(proof,indent=2)+"\n").encode())
print(json.dumps(pins))
