from pathlib import Path

base=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
text=(base/"qualify_arm_context_observation_repair.py").read_text(encoding="utf-8")
text=text.replace('frozen = root / ".cache/p6-full-closure/observation-refresh-v1/native-repair"','frozen = root / ".cache/p6-full-closure/runtime-transport-policy-v1/native-first"')
text=text.replace('report = base / "actual-arm-context-observation-repair"','report = base / "actual-arm-context-runtime-policy"')
text=text.replace('assert first == second and len(first) == 21','assert first == second and len(first) == 22')
(base/"qualify_arm_context_runtime_policy.py").write_text(text,encoding="utf-8",newline="\n")
