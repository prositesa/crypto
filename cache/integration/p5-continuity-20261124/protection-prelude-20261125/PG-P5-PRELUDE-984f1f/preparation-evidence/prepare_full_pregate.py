"""Adapt only our preserved workflow helper as source text, never execute product."""
import ast
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Helper adaptation cwd differs")
old = ROOT.parent / "plan-return-verify-20261125/.cache/plan-return-verify-20261125/full_pregate_02f238.py"
text = old.read_text(encoding="utf-8")
for before, after in (
    ('HEAD = "02f238356a415f211f2aa0e16f1eea0af86df4fe"', 'HEAD = sys.argv[1]'),
    ('ec2d3cea04b76ebaba0b2b26d5803f04dc272741', '04759646e33bc9a295fd161429615ec1bff716a3'),
    ('LABEL = "PG-P5-PLAN-02f238"', 'LABEL = "PG-P5-PRELUDE-" + HEAD[:6]'),
    ('plan-return-verify-20261125', 'protection-prelude-20261125'),
    ('owned_plan_static_workflow', 'owned_prelude_static_workflow'),
    ('report.name.startswith("mypy-02f238356a-")', 'report.name.startswith("mypy-" + HEAD[:10] + "-")'),
):
    if before not in text:
        raise RuntimeError("Expected exact old workflow anchor")
    text = text.replace(before, after)
ast.parse(text)
(HERE / "full_pregate.py").write_text(text, encoding="utf-8", newline="\n")
