"""Run only explicitly released affected A13/B12 correctness, never timing."""
import importlib.util
import json
import sys
import traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUNDLE, HEAD, IMAGE, MANIFEST_SHA, ZIP_SHA, inventory, load, require, sha, verify, write
ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = Path(__file__).resolve().parent
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P5-E2-PRIVATE-SNAPSHOT-ALLOCATION-SOURCE-20261028"
SOURCE = ARCHIVE / "source"
require(len(sys.argv) == 3 and sys.argv[1] in {"A", "B"}, "LEG and exact ROOT release path required before Docker")
LEG, release_path = sys.argv[1], Path(sys.argv[2]).resolve()
require(release_path.is_relative_to(ROOT / ".cache/continuation-20261024"), "release outside canonical cache")
release_sha = sha(release_path.read_bytes())
release = load(release_path)
controls = {name: sha((BASE / name).read_bytes()) for name in BUNDLE}
manifest = load(ARCHIVE / "manifest.json")
require(sha((ARCHIVE / "manifest.json").read_bytes()) == MANIFEST_SHA and manifest["head"] == HEAD and len(manifest["files"]) == 1579, "exact source manifest required")
require(release["status"] == "RELEASED_AFTER_INDEPENDENT_REVIEW" and release["source_head"] == HEAD and release["source_manifest_sha256"] == MANIFEST_SHA and release["source_zip_sha256"] == ZIP_SHA and release["bundle"] == controls, "ROOT release does not bind source/control bundle")
review_spec = release["independent_runner_review"]
review_path = Path(review_spec["path"]).resolve()
require(review_path.is_relative_to(ROOT / ".cache/continuation-20261024") and sha(review_path.read_bytes()) == review_spec["sha256"], "runner review changed")
review = load(review_path)
require(review["status"] == "CLOSED" and review["findings_count"] == 0 and review["bundle"] == controls and review["source_head"] == HEAD, "exact runner review not CLOSED")
source_review_path = BASE.parent / "independent-review-by-phase.json"
require(sha(source_review_path.read_bytes()) == "11e0c9fa5cbf7901934c6b27c3e1094f4405499446efba76a83e932041c81989", "source review changed")
verify(SOURCE, manifest["files"])
spec = importlib.util.spec_from_file_location("allocation_host_frozen_gate", SOURCE / "scripts/linux_gate.py")
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
def intact():
    require(sha((ARCHIVE / "manifest.json").read_bytes()) == MANIFEST_SHA and sha((ARCHIVE / "source.zip").read_bytes()) == ZIP_SHA, "source manifest/ZIP drift")
    require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == manifest["files"], "full source inventory drift")
    verify(BASE, controls)
    require(sha(release_path.read_bytes()) == release_sha and sha(review_path.read_bytes()) == review_spec["sha256"] and sha(source_review_path.read_bytes()) == "11e0c9fa5cbf7901934c6b27c3e1094f4405499446efba76a83e932041c81989", "release/review drift")
intact()
tag, image_key = gate.runner_tag("amd64", SOURCE)
require(gate._image_exists(tag) and gate._image_id(tag) == IMAGE, "qualified local image unavailable; no build/download")
out = BASE / ("native-" + LEG)
out.mkdir(exist_ok=False)
container = gate.ContainerSpec(image=IMAGE, command=gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "-B", "-X", "pycache_prefix=/scratch/allocation-inner-" + LEG, "/allocation-control/inner.py", LEG, json.dumps(controls, sort_keys=True, separators=(",", ":")))), mounts=(gate.source_mount(SOURCE), gate.Mount(target=gate.SCRATCH), gate.Mount(target="/allocation-control", source=str(BASE), kind="bind", readonly=True), gate.Mount(target="/allocation-archive", source=str(ARCHIVE), kind="bind", readonly=True), gate.Mount(target="/allocation-evidence", source=str(out), kind="bind")), labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", "P5-E2-PRIVATE-SNAPSHOT-AFFECTED-" + LEG), (gate.LABEL_KEY + ".step", "affected-correctness")))
result = {"status": "RUNNING", "source_head": HEAD, "source_manifest_sha256": MANIFEST_SHA, "source_zip_sha256": ZIP_SHA, "bundle": controls, "leg": LEG, "image_tag": tag, "image_id": IMAGE, "timing_credit": 0, "OP2_correctness_included": LEG == "A", "whole7_replay": False, "acceptance_exit": 1}
write(out / "running.json", result)
try:
    outcome = gate.run_container(container, out / "container.log", timeout_s=gate.PYTEST_TIMEOUT_S)
    result.update(container_exit=outcome.exit_code, timed_out=outcome.timed_out, official_result=outcome.result)
    require(not outcome.timed_out and outcome.exit_code == 0 and outcome.result is not None, "container/prepare/run failed")
    official = outcome.result
    require(official["machine"] == "x86_64" and official["python"] == "3.14.8" and set(official["steps"]) == {"snapshot", "install", "run"} and all(s["exit"] == 0 for s in official["steps"].values()), "official Linux preparation/runtime not qualified")
    require(official["steps"]["snapshot"]["files"] == 1579 and official["steps"]["snapshot"]["skipped"] == 0, "official snapshot differs")
    native = load(out / "native-result.json")
    require(native["status"] == "AFFECTED_CORRECTNESS_GREEN_ONLY" and native["acceptance_exit"] == 0 and native["source_ZIP_controls_scratch_before_after_held"] is True, "native affected result unqualified")
    result.update(status="AFFECTED_CORRECTNESS_GREEN_ONLY", native=native, acceptance_exit=0)
except BaseException as exc:
    result.update(status="RED_OR_UNQUALIFIED", failure=str(exc))
    (out / "host-failure.log").write_text(traceback.format_exc(), encoding="utf-8")
finally:
    try:
        intact()
        require(gate._image_id(tag) == IMAGE, "image tag drift")
        result["source_ZIP_controls_reviews_image_before_after_held"] = True
    except BaseException as exc:
        result.update(status="RED_OR_UNQUALIFIED", identity_failure=str(exc), acceptance_exit=1)
    result["evidence_hashes"] = {p.name: sha(p.read_bytes()) for p in out.iterdir() if p.is_file() and p.name != "qualified.json"}
    write(out / "qualified.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"official_result", "native", "bundle"}}), flush=True)
raise SystemExit(result["acceptance_exit"])
