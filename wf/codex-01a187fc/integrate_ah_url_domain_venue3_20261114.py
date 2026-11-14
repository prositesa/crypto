"""Integrate the claimed narrow source3 and preserve actual failures in the same commit."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
D = R / ".cache/p5-ah-r17j-root3-r2"
TA = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113"
digest = lambda b: hashlib.sha256(b).hexdigest()
freeze_raw = (D / "ROOT_SOURCE3_R2_FREEZE.json").read_bytes()
assert digest(freeze_raw) == "aefccb2c8da48d39ae0447150126758c5df3c39f6e57e3ca87f172664a32de03"
freeze = json.loads(freeze_raw)
type_raw = (R / ".cache/p5-factory-r5-type4/r7-failed2-v1/MYPY2_RESULT.json").read_bytes()
assert digest(type_raw) == "df1ed235201e810b8cd1ab4f96d310a8359823dec837406508eea480be5a13f7"
assert json.loads(type_raw)["all_input_identity"]
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
parent = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip()
assert parent == "51d58f0e8bf59b28173ffe096330f1c089bcb572"
changes = []
for name, row in freeze["files"].items():
    assert name != "deploy/router/bootstrap.toml"
    p = W / name
    before = p.read_bytes()
    after = Path(row["delivery_path"]).read_bytes()
    assert digest(before) == row["before_sha256"], name
    assert digest(after) == row["after_sha256"], name
    changes.append((p, before, after))
at = datetime.now(timezone.utc).isoformat()
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    index = next(i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s)
    text = lines[index]
    text = text.replace("Frozen physical sourcecdae8ce6/tree72d4; docs-only current commits.", "Physical SOURCE3 delivery onPR181 parent51d58: endpoint8b9accd9/Domain e3a8d4cf/VEN16f32a4b. ActualAH_I was priorcdae/72d4; source3 currentqualificationOPEN, no passestransferred automatically.")
    text = text.replace("Root cache3 URL true module doc +real Domain guards +exactVEN17rows frozenaefccb2c/configuredRuff3PASS; PFSguard stillseparate, independentreview/types/runtimeOPEN.", "RootPHYSICAL3 URL true module doc +real Domain guards preserving originalValueError/order +exactVEN17rows, freezef8a7->aefccb2c/configuredRuff3PASS. Existingmodelfaultparametrization adds21causalcasesUNRUN, old20rows/scannerunchanged. PFSguard/HYG stillRED, independentbatchreview/types/affectedruntimeOPEN; WIPnotready.")
    text = text.replace("Author fixes only actualfailed2 R7 using truthful narrowing/definingimports; no castevasion/ignore, no physical integration.", "ActualR7 failed2 MypyRED41 df1ed235/37.346s/source2112+contextheld30f018da. Rootidentifiednullableidentity-comparisonrefinement; same-objecttypedlocals R8repairactive withoutcast/Any/ignore, onlyfailed2. FactoryphysicalintegrationstillOPEN; diagnostics onexplicitfrozencdaecontext, currentRoot3dependencyqualificationrequired.")
    text = text.replace("IndependentwholeR5+deltaR6/R7reviewOPEN", "IndependentwholeR5+deltaR6/R7/R8reviewOPEN")
    lines[index] = text
    for i, value in enumerate(lines):
        if value.startswith("| P5 Native-owned PAPER quote consumer |"):
            lines[i] = "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / recovery_source / win-naji; PR181 | PHYSICALRoot3 endpoint8b9a/Domain e3a8/VEN16f3 frozenaefc/configuredRuff3PASS, no scanner relaxation, originalrefusalpreserved. OriginalactualAH_I2835P4F126c and1185REDheld; PFSguard/HYG/sourcequalification/review/21newcausalmodels/runtime19 remainOPEN. |"
        elif value.startswith("| P5 genuine native PAPER input factory |"):
            lines[i] = "| P5 genuine native PAPER input factory | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | R4OPEN4/9e639700, R5actual35RED, R6actual25RED retained. R7actualfailed2Mypy41REDdf1e/source2112held; same-objecttypedlocalR8repairactive, no casts/ignore. Cleanad20/23bc held; exactfailed2 next onfrozencdaecontext. No physicalfactoryintegration/default/batchreview/fullacceptance. |"
        elif value.startswith("| Phase 5 full closure |"):
            lines[i] = "| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. RootURL/Domain/VEN3 PHYSICAL repairaefc, currentaffectedchecks+batchreviewOPEN; actualoldAH2835P4F held. Factoryactual35/25/41RED, R8failed2repairactive; candle/HYG/genuineowner/default wiring pending. FirstPAPER/full17exits/gates/ARM/review/merges/release-deploy OPEN. |"
    changes.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    text = text.replace("نسخة إصلاح الرابط وحراسةDomainوسجلVENالثلاثية محفوظةaefccb2c وRuffناجح؛ مراجعتها وحراسةPFS وفحصها التشغيلي باقية.", "طُبّق إصلاح الرابط وحراسةDomainوسجلVENعلى فرعPR181 منaefccb2c (ثلاثة ملفات، Ruffناجح، دون تغيير خوارزمية الفحص أو رسائل الرفض). اختبارا الحراسة السببيان يشملان21حالة جديدة عبر النطاقات الثلاثة؛ تشغيلها وحراسةPFS وإصلاحHYG والتأهيل الحالي والمراجعة المجمعة باقية.")
    needle = "يُصلح المؤلف الملفين فقط فيR7، ثم يفحصان وتراجع الوصلة مستقلا."
    assert needle in text
    text = text.replace(needle, "فحصR7 الفعلي للملفين سجل41خطأ (df1ed235)؛ السبب المحدد تنقيح الأنواع عند مقارنة الهوية مع lookupقابللـNone. إصلاحR8 يحتفظ بمراجع محلية typed إلى الكائن نفسه قبل المقارنة، دون castأوAnyأوتعطيل فحص. نتائج35/25/41محفوظة؛ الفحص التالي للملفين الفاشلين فقط والمراجعة المستقلة مفتوحان.")
    changes.append((p, before, text.encode("utf-8")))
for p, before, after in changes:
    assert p.read_bytes() == before, str(p)
for p, before, after in changes:
    p.write_bytes(after)
source_paths = list(freeze["files"])
for root in (W, R):
    paths = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"] + (source_paths if root == W else [])
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "fix: guard statistics segments and keep endpoint reference in documentation", "--", *paths], cwd=root, env=environment, check=True)
    print("COMMIT", str(root), subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
proof = {"at": at, "status": "SOURCE3_PHYSICALLY_COMMITTED_CURRENT_CHECKS_OPEN", "source_parent": parent, "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip(), "source_tree": subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=W, text=True).strip(), "freeze_sha256": digest(freeze_raw), "files": freeze["files"], "oldAHresult": "126c97d2631d916b0fb5b7b8c6276732a494288adb9c4195f35d13245ae3799e", "factory_actual41_result": digest(type_raw), "old_passes_not_relabelled": True, "independent_batch_review": "OPEN", "runtime": "UNRUN", "phase5": "OPEN"}
raw = json.dumps(proof, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
with (D / "ROOT_PHYSICAL_SOURCE3_INTEGRATION.json").open("xb") as f:
    f.write(raw)
with (TA / "ACTIONS_01A1D35D.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": at, "action": "physical_root3_and_actual_factory41_recorded", "proof_sha256": digest(raw), "source_commit": proof["source_commit"], "phase5": "OPEN"}, ensure_ascii=False) + "\n")
print("INTEGRATION_SHA256", digest(raw))
