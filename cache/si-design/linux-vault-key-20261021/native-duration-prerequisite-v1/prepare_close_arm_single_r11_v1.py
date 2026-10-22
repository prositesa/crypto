"""Prepare completed-epoch metadata closer only. No candidate/container execution."""
import ast
import hashlib
from pathlib import Path

H = Path(__file__).resolve().parent
source = H / "close_arm_split_runtime_r11_v1.py"
text = source.read_text(encoding="utf-8")
changes = []


def change(before, after, count=1):
    global text
    assert text.count(before) == count, (before, text.count(before))
    text = text.replace(before, after)
    changes.append((before, after, count))


change('"arm-split-runtime"', '"arm-single-runtime"')
change('"arm-split-root-release-v3.json"', '"arm-single-root-release-v1.json"', 2)
change('73b98f5b2b2ff5d967b8c171fd161e3c9d2a1a57cd13cdff4df5f37c6ddffa21', 'f64acd1f1d9189e5e71fcfb2a0a32d11e325c2942c7b96fe00c473ea23ea865b')
change('"arm-split-plan-r11-v3.json"', '"arm-single-plan-r11-v1.json"', 2)
change('e815eda59b69899b31c960eeafaf044f464a098be6a8ec61e2e3cc24af0a96f4', 'd9c601ede6e2cc4cd950e591f16969e2a41b23e3d75740b6d5ef8c291478f4ec')
change('"arm_split_host_r11_v3.py"', '"arm_single_host_r11_v1.py"', 2)
change('f248104b757ea62a43f91068f9e5686d86ed69b6836e7da7e077509217cb4630', 'd43f5e62aa30d2f4e0269054a80d9befa13aaff96f1b5629dc2ed3c76c99cc8e')
change('"arm_split_inner_r11_v1.py"', '"arm_single_inner_r11_v1.py"', 2)
change('''    cohorts = plan["cohorts"]
    assert [(row["leg"], row["cohort"], row["expected_cases"]) for row in cohorts] == [("A", "NEW43", 43), ("A", "GLOBAL4", 4), ("B", "NEW43", 43), ("B", "GLOBAL4", 4)]
    assert 1 <= len(terminal["cohorts"]) <= 4''', '''    reuse = plan["reused_complete_A_NEW43"]
    assert all(sha(HERE / p) == value for p, value in reuse["artifact_pins"].items())
    reused_receipt = read(HERE / reuse["receipt_path"])
    assert reused_receipt["status"] == "GREEN_SELECTED_COHORT_ONLY" and reused_receipt["exit"] == 0
    reused_A43 = reused_receipt["proof"]["collected_unique_nodeids"]
    assert reused_A43 == reuse["expected_nodeids"] and len(set(reused_A43)) == 43
    assert sha(Path(release["prior_split_root_review_path"])) == release["prior_split_root_review_sha256"] == "93587714ac69b55c8e384c86f87c7cb9a7b01989360c9c678bb86b0000c2eb2b"
    assert sha(Path(release["prior_split_independent_execution_review_path"])) == release["prior_split_independent_execution_review_sha256"] == "02d4782194ef165e2839db3733d25a8ec9d0d41b22ed60e1bdd8e2b4d1cad62a"
    assert sha(HERE / "arm-split-runtime-completed-author-packet-r11-v1.json") == release["prior_split_author_packet_sha256"] == "74a0b7ebc885d7e928b2b15c45fbee3b0930813566fed12b276ea2c1d12f8217"
    cohorts = plan["cohorts"]
    assert [(row["leg"], row["cohort"], row["expected_cases"]) for row in cohorts] == [("B", "NEW43", 43), ("A", "CLOCK", 1), ("B", "CLOCK", 1), ("A", "HYG", 1), ("B", "HYG", 1), ("A", "SUPPRESS", 1), ("B", "SUPPRESS", 1), ("A", "SCOPE", 1), ("B", "SCOPE", 1)]
    assert 1 <= len(terminal["cohorts"]) <= 9''')
change('name.startswith("duration-arm-split-")', 'name.startswith("duration-arm-single-")')
change('green = len(completed) == 4', 'green = len(completed) == 9')
change('''            one = next(row["ids"] for row in completed if row["leg"] == leg and row["cohort"] == "NEW43")
            two = next(row["ids"] for row in completed if row["leg"] == leg and row["cohort"] == "GLOBAL4")''', '''            one = reused_A43 if leg == "A" else next(row["ids"] for row in completed if row["leg"] == "B" and row["cohort"] == "NEW43")
            two = [node for row in completed if row["leg"] == leg and row["cohort"] != "NEW43" for node in row["ids"]]''')
change('ALL_FOUR_ARM_COHORTS_GREEN_DISJOINT_UNION47_PER_LEG', 'ALL_NINE_FRESH_ARM_COHORTS_GREEN_WITH_REUSED_COMPLETE_A43_DISJOINT_UNION47_PER_LEG')
change('"arm-split-harness-completed-root-review-v2.json"', '"arm-single-harness-completed-root-review-v1.json"')
change('"ARM_SPLIT_COMPLETED_AUTHOR_CLOSURE_GREEN" if green else "ARM_SPLIT_COMPLETED_AUTHOR_CLOSURE_RED"', '"ARM_SINGLE_COMPLETED_AUTHOR_CLOSURE_GREEN" if green else "ARM_SINGLE_COMPLETED_AUTHOR_CLOSURE_RED"')
change('"cohorts": completed, "disjoint_unions": unions,', '"cohorts": completed, "reused_complete_A_NEW43_artifact_pins": reuse["artifact_pins"], "disjoint_unions": unions,')
change('"arm-split-runtime-completed-author-packet-r11-v1.json"\n    assert not target.exists()', '"arm-single-runtime-completed-author-packet-r11-v1.json"\n    assert not target.exists()')
restored = text
for before, after, count in reversed(changes):
    assert restored.count(after) == count, after
    restored = restored.replace(after, before)
assert restored == source.read_text(encoding="utf-8")
ast.parse(text)
target = H / "close_arm_single_runtime_r11_v1.py"
assert not target.exists()
target.write_bytes(text.encode())
print(hashlib.sha256(target.read_bytes()).hexdigest())
