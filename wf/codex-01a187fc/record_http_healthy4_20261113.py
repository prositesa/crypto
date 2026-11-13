"""Record four actual healthy controls before remaining distinct HTTP cases."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/early-portal-20261113/DIAG-P6-HTTP-HEALTHY4-A"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actual_path = E / "ROOT_ACTUAL_RESULT.json"
assert sha(actual_path.read_bytes()) == "8d3e1fb5b2d7089bb06cbbc0221053f9e4b3a24f9fd1084bfe76779812cc6cfb"
a = json.loads(actual_path.read_bytes())
assert a["outcomes"] == {"passed": 4} and a["exit"] == a["deselected"] == 0
assert a["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and a["included_RAW_and_all_metadata_before_after_exact"]
p = E / "EXACT_LABEL_ABSENCE.json"
assert not p.exists()
p.write_text(json.dumps({"label_filter": "label=trader.linux-gate.label=DIAG-P6-HTTP-HEALTHY4-A",
    "chunk": "ed6216", "exit": 0, "stdout": "", "scope": "Exact label absence only; no removal"},
    indent=2) + "\n", encoding="utf-8", newline="\n")
for root, branch in [(R / ".claude/worktrees/p6-portal-request-admission", "codex/p6-portal-request-admission"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    p = root / "docs/HANDOFF.md"
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    raw = p.read_bytes()
    text = raw.decode("utf-8").replace("\r\n", "\n")
    assert "15Root+76HTTP=91ALLUNRUN" in text
    text = text.replace("15Root+76HTTP=91ALLUNRUN",
        "HTTPcurrent6f4 originalPG8GREEN/all2503held; firsthealthy4 actualPASS/CLEAN8d3e1fb5 (exactDATAcontext/realpairwrite/oldCSRFrotation/genuineoneuse re-pair); remaining87+formalaffected8NEXT")
    text = text.replace("15Root+76HTTPALL91UNRUN",
        "91total: healthy4PASS/CLEAN8d3e/all2503held, remaining87+formalaffected8NEXT")
    text = text.replace("## ملخص للمستخدم (Arabic summary for the user)\n",
        "## ملخص للمستخدم (Arabic summary for the user)\n\n- نجحت ضوابط حماية الطلبات الأربعة للمسار السليم، ومنها تدويرCSRF الصحيح وإعادة الاقتران الأصلية، مع ثبات المصدر. تشغيل الحالات٨٧ المتبقية ونطاقها الكامل والربط الفعلي والقبول النهائي باقية.\n", 1)
    tmp = p.with_name(".HANDOFF.http-healthy4.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert p.read_bytes() == raw
    os.replace(tmp, p)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record healthy original-cookie CSRF rotation and re-pairing controls"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("HTTP_HEALTHY4_RECORDED_REMAINING87_NEXT")
