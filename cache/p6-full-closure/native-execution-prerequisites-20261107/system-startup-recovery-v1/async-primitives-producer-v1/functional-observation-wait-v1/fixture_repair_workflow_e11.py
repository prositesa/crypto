"""Root-released one-call functional fixture correction; checked steps only."""
import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-system-startup-recovery")
Q = Path(__file__).resolve().parent
BASE = "ad51c67390fad387d4077fd3e8e5b91029a3ffbd"
TEST = "tests/unit/service/test_system_startup_recovery.py"


def git(*args):
    return subprocess.run(["git", *args], cwd=W, check=True, capture_output=True).stdout


def update_handoff(state):
    p = W / "docs/HANDOFF.md"
    raw = p.read_bytes()
    text = raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    if state == "CLAIMED":
        now = "E11 /root/e11_takeover CLAIM BEFORE ONE fixture call settings_at->_system_settings under Root release308cc; code not changed yet."
        row = "Root producer frozen0d/91b; E11 claims ONLY measured functional observer fixture call +Rule49 extension. Actual ad51 cleanRED1 at unheld8s baseline, originalheld2s subject never reached; six+hardeningUNRUN. No productdefault change."
        summary = "السبب الحالي فشل مراقبة القراءة عند8ثوان في الفحص التمهيدي؛ E11 استلم تغيير إعداد الاختبار الوظيفي فقط، وشرط الثانيتين وكل البيانات ثابتة. لا نتيجة native بعد التصحيح."
    else:
        now = "E11 /root/e11_takeover ONE original causal fixture call now uses existing _system_settings registered functional30000; whole test-module inverse exact, original2s/20k/128batch/foreign/financial/cleanup and all3product bytes exact. Rule49 extended in same correction. Source statics/Root narrow review/current defaultPG pending; no native-after readiness."
        row = "E11 one-call functional reportwait fixture repair SOURCE_WIP; full module inverse exact after only _system_settings->settings_at, all3product bytes exact. ad51 unheld baseline8sRED retained, production8s throughput UNQUALIFIED. Next Root fixtureACK/currentcleanPG then same7+H1-H5 underRoot turn; no native byauthor."
        summary = "تغيّر إعداد مراقبة الاختبار الأصلي إلى30ثانية بالمسار المسجل الموجود؛ شرط الثانيتين وكل البيانات والمنتج كما هي. الفشل القديم محفوظ، والتشغيل بعد التصحيح والمراجعة والفحص النظيف ما زالت مطلوبة."
    for i, line in enumerate(lines):
        if line.startswith("- **P5 SYSTEM startup recovery CURRENT:**"):
            lines[i] = "- **P5 SYSTEM startup recovery CURRENT:** " + now + " Original019 heldWriter cause and cbeb setupRED remain historical. Nonauthor integrated producer source review e1f5 CLOSED0_SOURCE_ONLY on0d; current ad51 official native cleanRED1 is UNHELD baseline observer timeout at actual registered8000ms, not measured held target. Six new +hardening uncollected under -x. Production8000ms throughput/default startup receipt/factory/full/nativeARM/phase5+6 acceptance remain OPEN. Evidence SAME SYSTEMQ/async-primitives-producer-v1/functional-observation-wait-v1/. Root owns next current-source review/prep/native and canonical pointer."
        elif line.startswith("| P5 SYSTEM startup recovery |"):
            lines[i] = "| P5 SYSTEM startup recovery | Root producer / E11 fixture successor / win-naji | " + row + " |"
        elif line.startswith("- P5 SYSTEM startup recovery:"):
            lines[i] = "- P5 SYSTEM startup recovery: " + summary
        elif line.startswith("- **E11 independent SYSTEM async integrated review CURRENT:**"):
            lines[i] = "- **E11 independent SYSTEM async integrated review CURRENT:** CLOSED0_SOURCE_ONLY exact0d486 producer, report e1f5ec25 +independent AST3180cdfc. Native/ad51 baselineRED remains separately OPEN; review does not close fixture/native/full/phase work. No reviewer product edits occurred before this later explicit one-call fixture release."
        elif line.startswith("| E11 independent SYSTEM async integrated review |"):
            lines[i] = "| E11 independent SYSTEM async integrated review | Codex /root/e11_takeover / win-naji | CLOSED0_SOURCE_ONLY exact0d486/e1f5 +3180 AST. Actual ad51 baselineRED and all post-remedy/whole acceptance separateOPEN. |"
    assert p.read_bytes() == raw
    p.write_bytes((eol.join(lines) + eol).encode("utf-8"))


if sys.argv[1] == "claim":
    assert git("rev-parse", "HEAD").decode().strip() == BASE
    assert not git("status", "--porcelain", "--untracked-files=no").strip()
    update_handoff("CLAIMED")
    git("add", "--", "docs/HANDOFF.md")
    print(git("commit", "-m", "docs: claim measured SYSTEM functional observer fixture correction").decode())
    print(git("push", "origin", "HEAD").decode())
    (Q / "FIXTURE_REPAIR_CLAIM_E11.json").write_bytes((json.dumps({"status": "CLAIMED_BEFORE_ONE_CALL_EDIT", "head": git("rev-parse", "HEAD").decode().strip(), "source_before": BASE, "release": "Root308cc one fixture call+HF+Rule49 extension; no product/native", "utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n").encode("utf-8"))
elif sys.argv[1] == "edit":
    assert not git("status", "--porcelain", "--untracked-files=no").strip()
    p = W / TEST
    old = p.read_bytes()
    lines = old.decode("utf-8").splitlines(keepends=True)
    tree = ast.parse(old.decode("utf-8"))
    case = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held")
    settings = next(n for n in case.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "settings" for t in n.targets))
    assert isinstance(settings.value, ast.Call) and isinstance(settings.value.func, ast.Name) and settings.value.func.id == "settings_at"
    assert lines[settings.lineno - 1].count("settings_at(") == 1
    lines[settings.lineno - 1] = lines[settings.lineno - 1].replace("settings_at(", "_system_settings(", 1)
    p.write_bytes("".join(lines).encode("utf-8"))
    current = ast.parse(p.read_text(encoding="utf-8"))
    node = next(n for n in current.body if isinstance(n, ast.FunctionDef) and n.name == case.name)
    changed = next(n for n in node.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "settings" for t in n.targets))
    assert changed.value.func.id == "_system_settings"
    changed.value.func.id = "settings_at"
    assert ast.dump(current, include_attributes=False) == ast.dump(tree, include_attributes=False)
    agents = W / "AGENTS.md"
    raw = agents.read_bytes()
    text = raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    before = "  product cause or weaken the subject watchdog, physical-state assertions or cleanup."
    assert text.count(before) == 1
    extension = before + eol + "  When a synchronous functional operation gains a bounded async observer, explicitly configure" + eol + "  its registered functional caller wait too: a long Writer wait does not set exec.report_wait_ms." + eol + "  Preserve actual product defaults and the separate watchdog when that watchdog is the subject."
    assert agents.read_bytes() == raw
    agents.write_bytes(text.replace(before, extension, 1).encode("utf-8"))
    update_handoff("AUTHORED")
    product = {}
    for path in ("src/trader/execution/engine.py", "src/trader/sys/service/oms_runtime.py", "src/trader/sys/service/order_records.py"):
        original = git("show", BASE + ":" + path)
        actual = (W / path).read_bytes()
        assert original == actual
        product[path] = hashlib.sha256(actual).hexdigest()
    proof = {"status": "ONE_CALL_AUTHORED_WHOLE_MODULE_INVERSE_EXACT_STATICS_PENDING", "source_before": BASE, "test_sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "whole_test_module_inverse_ast_exact": True, "product_bytes_exact": product, "changed_subject_budget": False, "actual_original_2s_20k_128batch_foreign_financial_cleanup": "EXACT_OUTSIDE_ONE_REGISTERED_FUNCTIONAL_SETTING_CALL", "production8s_throughput": "UNQUALIFIED", "native_after": "UNRUN"}
    (Q / "FIXTURE_REPAIR_SOURCE_PROOF_E11.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
    print("AUTHORED ONE CALL; product3exact; fulltestmoduleinverseexact; statics pending")
else:
    raise ValueError("claim or edit")
