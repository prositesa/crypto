"""Build an additional official-shape summary from saved actual raw; never launch native work."""
from pathlib import Path
import base64
import copy
import hashlib
import json
import sys
sys.dont_write_bytecode = True
CONTROL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CONTROL))
import si3_common as common

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
SOURCE = CACHE / "linux-archives/P6-SI3-GATE-ARM-SOURCE-20261027/source"
RESUME = CACHE / "p6-si3-vault-recovery-v1/gate-repair-v1/resume-20261028"
OUT = Path(__file__).resolve().parent

def save(path, value):
    common.require(not path.exists(), "preserve existing evidence: " + str(path))
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")

def main():
    old = json.loads((CONTROL / "before-summary-binding-r1/proofs.json").read_text(encoding="utf-8"))
    proofs = {name: json.loads(base64.b64decode(item["bytes_b64"], validate=True).decode("utf-8"))
              for name, item in old["entries"].items()}
    paths = {name: RESUME / filename for name, filename in {
        "adapter": "run_required_legs.py", "running": "running.json",
        "native-results": "native-results.json", "old-summary": "summary.json",
        "old-qualified": "fullgate-qualified.json", "observed-results": "observed-results.json",
        "failures": "failures.json", "pytest-A-log": "native-full-legs/pytest-A.log",
        "pytest-B-log": "native-full-legs/pytest-B.log"}.items()}
    paths["tools-log"] = SOURCE / ".cache/linux-gate/P6-SI3-AUTHORITATIVE-AFTER-REPAIR-20261027/run-0001/tools.log"
    paths["builder"] = Path(__file__).resolve()
    artifacts = {name: {"path": str(path), "sha256": common.sha(path.read_bytes())}
                 for name, path in paths.items()}
    actual, documents, gate, manifest = common.requalify_saved_gate(SOURCE, proofs, artifacts)
    failures = []
    controls = []
    def negative(name, change):
        docs, local_proofs, locks, hashes = copy.deepcopy(documents), copy.deepcopy(proofs), copy.deepcopy(actual["locks"]), {k:v["sha256"] for k,v in artifacts.items()}
        change(docs, local_proofs, locks, hashes)
        try:
            common.derive_saved_gate_summary(gate, manifest, local_proofs, docs, locks, hashes)
        except (ValueError, KeyError, TypeError):
            controls.append({"name": name, "rejected": True})
        else:
            failures.append(name)
    negative("missing-native-container", lambda d,p,l,h: d["native-results"].pop("pytest-B"))
    negative("foreign-native-container", lambda d,p,l,h: d["native-results"].update(foreign=d["native-results"]["tools"]))
    negative("foreign-raw-document", lambda d,p,l,h: d["raw-results"].update(foreign=d["raw-results"]["tools"]))
    negative("raw-native-runtime-mismatch", lambda d,p,l,h: d["raw-results"]["pytest-A"].update(python="3.14.7"))
    def both(d, key, change):
        for collection in ("native-results", "raw-results"):
            change(d[collection][key])
    negative("wrong-native-runtime", lambda d,p,l,h: both(d, "pytest-A", lambda r:r.update(python="3.14.7")))
    negative("wrong-native-machine", lambda d,p,l,h: both(d, "pytest-B", lambda r:r.update(machine="aarch64")))
    negative("missing-install-step", lambda d,p,l,h: both(d, "pytest-A", lambda r:r["steps"].pop("install")))
    negative("nonzero-setup-exit", lambda d,p,l,h: both(d, "pytest-A", lambda r:r["steps"]["install"].update(exit=1)))
    negative("wrong-snapshot-inventory", lambda d,p,l,h: both(d, "pytest-A", lambda r:r["steps"]["snapshot"].update(directories=154)))
    negative("wrong-passing-count", lambda d,p,l,h: both(d, "pytest-B", lambda r:r["steps"]["pytest-B"]["report"].update(outcomes={"passed":39443})))
    negative("collection-error-not-credit", lambda d,p,l,h: both(d, "pytest-A", lambda r:r["steps"]["pytest-A"]["report"].update(outcomes={"passed":39444,"error":1})))
    negative("skipped-not-credit", lambda d,p,l,h: both(d, "pytest-A", lambda r:r["steps"]["pytest-A"]["report"].update(skips={"anything":1})))
    negative("deselection-not-credit", lambda d,p,l,h: both(d, "pytest-A", lambda r:r["steps"]["pytest-A"]["report"].update(deselected=1)))
    negative("source-lock-mismatch", lambda d,p,l,h: l.update({"requirements.lock":"0"*64}))
    negative("foreign-raw-provenance", lambda d,p,l,h: h.update({"pytest-A-log":"0"*64}))
    negative("incomplete-old-summary-schema", lambda d,p,l,h: d["old-summary"].pop("source_unchanged_after"))
    negative("old-summary-red", lambda d,p,l,h: d["old-summary"].update(verdict="RED"))
    negative("source-before-after-not-held", lambda d,p,l,h: d["old-qualified"].update(all_source_ZIP_image_before_after_held=False))
    common.require(not failures, "negative raw/schema controls unexpectedly accepted: " + str(failures))
    save(OUT / "controls.json", {"status":"PASS","positive_actual_raw_re_evaluation":1,
        "negative_cases":controls,"negative_count":len(controls),"native_runs":0,
        "raw_records_or_original_proofs_modified":False})
    save(OUT / "canonical-summary.json", actual)
    receipt = {"schema":"si3-canonical-fullgate-binding-v1",
        "status":"QUALIFIED_CANONICAL_FULL_GATE_SUMMARY_FROM_SAVED_RAW",
        "source_head":manifest["head"],
        "source_manifest_sha256":common.sha((SOURCE.parent/"manifest.json").read_bytes()),
        "source_zip_sha256":manifest["archive_sha256"],"source_pins":1513,
        "image":actual["image"],"runtime":{"python":"3.14.8","machine":"x86_64","platform":"linux"},
        "locks":actual["locks"],"counts":actual["counts"],
        "frozen_gate_sha256":manifest["files"]["scripts/linux_gate.py"],
        "canonical_summary_sha256":common.sha((OUT/"canonical-summary.json").read_bytes()),
        "original_summary_sha256":old["entries"]["fullgate-summary"]["sha256"],
        "original_qualification_sha256":old["entries"]["fullgate-qualified"]["sha256"],
        "artifacts":artifacts,"native_runs":0,"synthetic_native_results":False,
        "qualification":"Parsed exactly one actual native result marker from each of three held raw logs, required exact equality to saved native-results, invoked unchanged frozen observe/compare, checked exact steps/counts/runtime/source ZIP/locks and original historical source+image held receipt.",
        "historical_image_before_after_provenance":"Original fullgate-qualified receipt11993; current Docker image is separately checked by controller execute before and after released mutation run.",
        "current_source_ZIP_and_canonical_locks_before_after_held":True,
        "controls_sha256":common.sha((OUT/"controls.json").read_bytes())}
    save(OUT / "canonical-qualified.json", receipt)
    updated = copy.deepcopy(old)
    for name, file in (("canonical-fullgate-summary","canonical-summary.json"),("canonical-fullgate-qualified","canonical-qualified.json")):
        path=OUT/file;raw=path.read_bytes()
        updated["entries"][name]={"path":str(path),"sha256":common.sha(raw),"bytes_b64":base64.b64encode(raw).decode("ascii")}
    common.require({name:updated["entries"][name] for name in old["entries"]} == old["entries"], "original11proofobjects differ")
    (CONTROL/"proofs.json").write_text(json.dumps(updated,indent=2)+"\n",encoding="utf-8",newline="\n")
    provenance=json.loads((CONTROL/"provenance.json").read_text(encoding="utf-8"))
    provenance["summary_binding_repair"]={"failure":"root execution failed before Docker/outdir at absent old summary policy field; original review/release historical unqualified",
        "preimages":"before-summary-binding-r1/","original_bundle_sha256":"06c1f78e9f75bc66da59b43d2d2c88e0c9ddae4489292ffb77d26af82f7ba8de",
        "builder_sha256":common.sha(Path(__file__).read_bytes()),
        "canonical_summary_sha256":receipt["canonical_summary_sha256"],
        "canonical_qualified_sha256":common.sha((OUT/"canonical-qualified.json").read_bytes()),
        "controls_sha256":receipt["controls_sha256"],
        "original11proofobjects_byteexact":True,"raw_native_results_unchanged":True,
        "frozen_observe_compare_unchanged":True,"new_native_runs":0,
        "review_release":"NEW exact bundle independent review and source-bound Root execution release mandatory"}
    (CONTROL/"provenance.json").write_text(json.dumps(provenance,indent=2)+"\n",encoding="utf-8",newline="\n")
    current_proofs=common.proof_documents(CONTROL,check_original=True)
    common.validate_gate_companion(CONTROL,SOURCE,current_proofs)
    print(json.dumps({"status":"PREPARED_NO_NATIVE","canonical_summary_sha256":receipt["canonical_summary_sha256"],
        "canonical_qualified_sha256":common.sha((OUT/"canonical-qualified.json").read_bytes()),
        "negative_controls":len(controls),"old11proofobjects_retained":True,"native_runs":0}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
