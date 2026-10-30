from pathlib import Path
import hashlib
import json
import re
import subprocess
import tomllib

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
packets = (
    ("safebox/clock-v2/READY.json", "e5f3ba10d53c4aa2f8a6b1a5e5baef008d387371407646999c0ab7bbeb0c8b13", "source"),
    ("production-core-tests/ready-static.json", "c1ba05fb82878949db6c5dcc1b3fe4ff73eee735d3c35401edebb37888dbc5c4", "source"),
    ("production-image/ready-static.json", "7da0562b43355aead3ae32595525ef017fc1125f7623158b330900cd6b15fd92", "source_sha256"),
    ("image-context-v2/ready-static.json", "21607feee948ede0ab19eb75ef2d5b6331337225b20d3f9f6aa0e129b096873d", "source_sha256"),
)
pins = {}
for name, digest, key in packets:
    path = base / name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    packet = json.loads(path.read_text(encoding="utf-8"))
    for filename, value in packet[key].items():
        pin = value if isinstance(value, str) else value["sha256"]
        assert hashlib.sha256((repo / filename).read_bytes()).hexdigest() == pin, filename
        assert b"\r" not in (repo / filename).read_bytes()
        pins[filename] = pin
path = base / "production-safebox-test-v1/READY.json"
assert hashlib.sha256(path.read_bytes()).hexdigest() == "f1feebe5f3281f0de5e1aec0f1bf07304b77fe766d44b81f22717ff80bd4077a"
packet = json.loads(path.read_text(encoding="utf-8"))
filename = packet["test_path"]
assert hashlib.sha256((repo / filename).read_bytes()).hexdigest() == packet["test_sha256"]
pins[filename] = packet["test_sha256"]
root_source = {
    "src/trader/sys/service/brain.py": "97cf49ce5daa261e7ea5fa84fa3eb36f8cba879db6b2366693fef9c4a0530f5a",
    "src/trader/sys/service/brain_admin.py": "2c469481796a863e042f153fcddcb7a4f6aacd12bf234b7358a46758b5e42201",
    "src/trader_safebox/attestd/runtime.py": "50c6ab317a6c90304856532ae7e3c7e98bf6c462a7a89b54bc2e01aaf02c9d36",
}
for filename, pin in root_source.items():
    assert hashlib.sha256((repo / filename).read_bytes()).hexdigest() == pin, filename
    pins[filename] = pin
assert len(pins) == 18
# Requalify the Root-owned three source files against their final current inputs.
# Worker-owned checks remain reusable; no unrelated already-passing native scope is repeated.
python = root / ".venv/Scripts/python.exe"
for label, args in (
    ("ruff", ["ruff", "check", "--no-cache", *root_source]),
    ("format", ["ruff", "format", "--check", *root_source]),
    ("mypy", ["mypy", "--strict", *root_source]),
):
    result = subprocess.run([str(python), "-I", "-m", *args], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (base / ("production-root-final-" + label + ".log")).write_bytes(result.stdout)
    print(result.stdout.decode("utf-8", "replace"), flush=True)
    assert result.returncode == 0, label
mf = repo / "src/trader_safebox/data/MANIFEST.toml"
original_mf = mf.read_bytes()
before = tomllib.loads(original_mf.decode("utf-8"))
text = original_mf.decode("utf-8")
affected = {name for name in pins if name.startswith(("src/trader_safebox/", "tests/safebox/"))}
assert len(affected) == 7
for name in sorted(affected):
    pattern = re.compile(r'(\[\[file\]\]\npath = "' + re.escape(name) + r'"\nkind = "FILE"\nsha256 = ")[0-9a-f]{64}(")')
    matches = list(pattern.finditer(text))
    if matches:
        assert len(matches) == 1
        text = pattern.sub(lambda m: m[1] + pins[name] + m[2], text)
    else:
        assert not any(row["path"] == name for row in before["file"])
        text += '\n[[file]]\npath = "' + name + '"\nkind = "FILE"\nsha256 = "' + pins[name] + '"\n'
after = tomllib.loads(text)
old_rows = {row["path"]: row for row in before["file"]}
new_rows = {row["path"]: row for row in after["file"]}
assert set(new_rows) - set(old_rows) == {"src/trader_safebox/attestd/identity.py", "tests/safebox/attestd/test_production_inputs.py"}
for name, row in old_rows.items():
    if name not in affected:
        assert new_rows[name] == row, name
assert {k:v for k,v in before.items() if k != "file"} == {k:v for k,v in after.items() if k != "file"}
for row in after["file"]:
    assert hashlib.sha256((repo / row["path"]).read_bytes()).hexdigest() == row["sha256"], row["path"]
assert mf.read_bytes() == original_mf
mf.write_text(text, encoding="utf-8", newline="\n")
receipt = {
    "state": "SOURCE_STATIC_ADOPTED_FIRST_NATIVE_UNRUN_WHOLE6_OPEN",
    "owner": "ROOT01a187fc / win-naji",
    "source": pins, "manifest_changed_only_FILE_rows": sorted(affected),
    "all_other_manifest_rows_kinds_dependencies_invariants_held": True,
    "actual_composition": "Core actual journal/Clock/publisher/native reader and Adminfsync->contextfsync->relay; Root production helper uses concrete protected ClockProbe+same-loaded AccountHomes; attestd actual default factory uses one helper+realSboxClient+AccountBindings after release/adoption and bounded one cleanup owner.",
    "image_context": "Exactly25 DATA files:19router+4lockedARMwheels+lock+inventory, Home/Probe root0:0/0555 andcoordinator0644; actualartifact refresh/build/release UNRUN.",
    "limits": "Unit synthetic owner/profile/custody seams do not prove nativeRoot/1120/Core1001/RO/P0/installedrelease/provider readiness or approval. No public schema, TW2, capability, CLI budget, key or credential authority expanded.",
}
(base / "production-composition-source-adoption.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] = "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Whole6 OPEN then7then8; PR48draft/unready/noauto-merge. Adopted actualproductioncomposition18files/source-staticGREEN (account-custody-v1/production-composition-source-adoption.json): Core2+newtest, IMAGE2+newtest, SBoxCLOCK5+runtime1+newtest, exactimagecontext5(full25DATA/HomeProbe0555/coor0644). MFonly7FILErows(5changed+2new), allotherkinds/locks/TW2/invariantsheld. FIRSTnative architecture/newfactories/newCLOCK/affectedcontext andoldinputs UNRUN; actualartifactrefresh pending. Crossprovider runtime3b9c SOURCEstaticGREEN withtest898aheld, actualcausalbaseline1FAIL03346preserved/earlierBB6UNQUAL; failed+affectednative inprogress. Retained qualified ec136 architecture9/newaccount139/oldCore23/RootHome14 and5e10 newRootCLOCK62, CoreIR13repair4/oldRED15fc, priorclock143/live50 remain validonlyforstatedinputs; no replayorwholeacceptance. IndependentIR01-13CLOSED40889 at00e; SAMEreviewer reviewingnewsource, no newbatchapprovalyet. PublishedmainPR52actuallyMERGED5edc5b805e2e42c1430a9148a3ed856a99452b2d/heade6f0ba85c; canonicalordinarymergee609 pendingpointerpush, PR48dependencyintegrationnotyetdone; affectedarchitecturequalificationrequired. NativeARMfirst82ee INFRA_BUSY120851/no tests; targetRoot/Core1001/1120/RO/P0 remainsUNRUN. ActualIMAGEselection/helperbarrier/approvedbaseline/SI9/STATUS/canary/logout/currentwheel+offlinepayload/fullgates/mutations/verifiedmainmerge/release/deploy remainOPEN. Sync81866LOCK_BUSY respected; no deployment orKimi message."
updates = {
    "| P6 Core actual account production wiring |": "| P6 Core actual account production wiring | ROOT01a187fc source2; coreworker test1 / win-naji | SOURCE/staticGREEN brain97cf49/brain_admin2c4694 +testb6625f(5functions/13cases). ActualsameClock+Journal ContextPublisher/nativeidentity, real Adminfsync->contextfsync->R7relay; cleanupbeforetypeddebtrefusal. production-composition-source-adoption.json; nativeFIRSTUNRUN, actualCore1001/mount/P0 unproven. |",
    "| P6 IMAGE actual account production wiring |": "| P6 IMAGE actual account production wiring | ROOT01a187fc / helperworker / win-naji | SOURCE/staticGREEN policy8a0bc7+spawnhelper5c1133+test e1caa8(9functions/15cases). Actual helperdaemon production_from_paths loadsprotectedProbe91416/Home55fc fromheldbytes/sameClock; coordinator2449 stays0644. VERSIONbrain_startup.observe unchanged2e682. NativeFIRSTUNRUN; no actualRoot/peer/P0 acceptance. |",
    "| P6 native peer CLOCK and Frozen boundary |": "| P6 native peer CLOCK and Frozen boundary | ROOT01a187fc / three workers / win-naji | Root6 retainedactualB62PASS653ee4 on5e10/ZIP7b874; nativeRootpositive3UNRUN. NOWadoptSBox5identityd956/accounts65d9/executionb485/helper16bd/testd655 SOURCE/staticGREEN; actualRootauth/strict13nonce/currentdomain/ownClock/cacheonlypostconnect/lifecycle-generation invalidate. Runtimeactualfactory50c6+testd011adopted; MFonly7FILErows, TW2/kinds/locks/invariants unchanged. Firstnew+affectednativeUNRUN/actualUID1120-Root0/RO/P0 unproven; numericprepidfdbirthrace remains explicitlimit. |",
    "| P6 actual Root module image context |": "| P6 actual Root module image context | ROOT01a187fc / helperworker / win-naji | SOURCE5/staticGREEN Dockerbab574/ignore5db703/build389fdb/tests d9bb+49de, closedrouter19/full25DATA; exactHome55fc+Probe91416 root0555/coor2449 root0644, unchanged4lockedARMwheels. New4+affected48=52cases FIRSTnativeUNRUN. Actualcontextartifact/wheel/offlinepayload refresh/build/target/release/deploy pending. |",
}
for prefix, value in updates.items():
    i = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[i] = value
prefix = "| P6 attestd actual default composition |"
row = prefix + " ROOT01a187fc / signedworker test1 / win-naji | SOURCE runtime50c6+testd011 SOURCE/staticGREEN; actualprotectedbudget->ONEhelper->actualSboxClient(sharedcharter/attest)+AccountBindings(identityhelper), sameClock/profiles; afterrelease/adoptlistener beforelisten/admission. _OwnedServer closesconnectionsbeforewait_closed; finiteonecleanupTask survivesrepeatedcancellation, closesidentityanchors/listener. New8literalnodes FIRSTnativeUNRUN; no readyaccount/approval/SI9/P0 claim. |"
indexes = [i for i,line in enumerate(lines) if line.startswith(prefix)]
if indexes:
    assert len(indexes) == 1
    lines[indexes[0]] = row
else:
    i = next(i for i,line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
    lines.insert(i+1,row)
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): حُفظ توصيل مصانع Core وRoot وattestd الفعلية مع قياس الهوية وإغلاق الموارد، وأضيف ملفا Root للصورة بسياق مغلق من ٢٥ ملفًا. فحوص المصدر ناجحة؛ يبدأ التحقق الأصلي المحدد. إصلاح الإلغاء قيد التحقق، والسادسة كاملة مفتوحة حتى القبول والربط والنشر المطلوب."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", *pins, "src/trader_safebox/data/MANIFEST.toml", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "feat(p6): compose actual account and identity owners at production startup"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
