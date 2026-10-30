from pathlib import Path

base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
text = (base / "qualify_arm_context_repair.py").read_text(encoding="utf-8")
text = text.replace('frozen = base / "repair-direntry-v1/native-repair"', 'frozen = root / ".cache/p6-full-closure/dependency-integration-20261030/native-first"')
text = text.replace('report = base / "actual-arm-context-repair"', 'report = base / "actual-arm-context-handle-repair"')
(base / "qualify_arm_context_handle_repair.py").write_text(text, encoding="utf-8", newline="\n")
