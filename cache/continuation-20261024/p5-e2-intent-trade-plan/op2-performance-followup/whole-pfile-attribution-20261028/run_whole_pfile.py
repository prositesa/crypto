"""Static preparation or ROOT-released one-shot seven-property attribution diagnostic."""
import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FILES, frozen, gate_module, inventory, packet, read, require, save, selector_preflight, sha

HERE = Path(__file__).resolve().parent

def image_state(image):
    done = subprocess.run(["docker", "image", "inspect", "--format", '{{.Id}}\n{{.Architecture}}\n{{.Os}}\n{{index .Config.Labels "trader.linux-gate.key"}}', image], capture_output=True, text=True, timeout=30, check=False)
    rows = done.stdout.strip().splitlines()
    require(done.returncode == 0 and len(rows) == 4, "existing image inspect; no build/pull")
    return dict(zip(("id", "architecture", "os", "gate_key"), rows))

def preflight():
    bundle, payload = packet(HERE)
    require(sha(Path(payload["canonical_root"]) / ".cache/p5-design/PLAN.md") == payload["effective_plan_sha256"], "effective plan changed")
    manifest = frozen(payload)
    lines = selector_preflight(Path(payload["archive"]) / "source", payload)
    for name in FILES:
        ast.parse((HERE / name).read_text(encoding="utf-8"), filename=name)
    return {"status": "STATIC_ONLY_NO_NATIVE", "bundle_sha256": sha(HERE / "bundle.json"), "payload_sha256": sha(HERE / "payload.json"), "source_head": payload["source_head"], "source_files": len(manifest["files"]), "manifest_sha256": payload["manifest_sha256"], "ZIP_sha256": payload["ZIP_sha256"], "literal_selectors": payload["selectors"], "reserved_request_names": [], "code_firstline_candidates": lines, "acceptance": False}

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    check = sub.add_parser("preflight")
    check.add_argument("--report", type=Path, required=True)
    run = sub.add_parser("execute")
    run.add_argument("--root-release", type=Path, required=True)
    run.add_argument("--root-release-sha256", required=True)
    args = parser.parse_args()
    prepared = preflight()
    if args.mode == "preflight":
        require(args.report.resolve().parent == HERE, "report only in owned cache directory")
        save(args.report, prepared)
        print(json.dumps(prepared))
        return 0
    bundle, payload = packet(HERE, prepared["bundle_sha256"])
    releasepath = args.root_release.resolve()
    require(releasepath.parent == HERE and sha(releasepath) == args.root_release_sha256, "ROOT exact release")
    release = read(releasepath)
    require(release.get("status") == "RELEASED_AFTER_INDEPENDENT_REVIEW" and release.get("diagnostic_only") is True and release.get("acceptance") is False and release.get("bundle_sha256") == prepared["bundle_sha256"] and release.get("payload_sha256") == prepared["payload_sha256"] and release.get("source_head") == payload["source_head"], "ROOT exact diagnostic release")
    review = release["independent_review"]
    reviewpath = Path(review["path"]).resolve()
    require(reviewpath.parent == HERE and sha(reviewpath) == review["sha256"], "review receipt bytes")
    reviewed = read(reviewpath)
    require(reviewed.get("status") == "CLOSED" and reviewed.get("findings_count") == 0 and reviewed.get("bundle_sha256") == prepared["bundle_sha256"] and reviewed.get("payload_sha256") == prepared["payload_sha256"], "independent exact helper review")
    idle = subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True, timeout=30, check=False)
    require(idle.returncode == 0 and not idle.stdout.strip(), "Docker not idle; no run, wait or retry")
    state = image_state(payload["image_id"])
    require(state == {"id": payload["image_id"], "architecture": "amd64", "os": "linux", "gate_key": payload["image_key"]}, "original exact image")
    source = Path(payload["archive"]) / "source"
    gate = gate_module(source)
    tag, key = gate.runner_tag("amd64", source)
    require(tag == "trader-linux-test:" + payload["image_key"] and key == state["gate_key"], "frozen image inputs")
    require((gate.SLOT_COUNT, gate.MEMORY_LIMIT, gate.PYTEST_TIMEOUT_S) == (6, "4g", 7200), "original resource policy")
    native = HERE / "native-once"
    native.mkdir(exist_ok=False)
    save(native / "reserved-once.json", {"status": "RESERVED_ONCE_NO_RETRY", **prepared, "release_sha256": args.root_release_sha256})
    env = {**gate.LEG_ENVIRONMENTS["B"], "LC_ALL": "C", "PYTHONHASHSEED": "1", "PYTHONDONTWRITEBYTECODE": "1", "HYPOTHESIS_PROFILE": "dev"}
    spec = gate.ContainerSpec(image=payload["image_id"], command=(gate.VENV_PYTHON, "-I", "-B", "/harness/inner.py", prepared["bundle_sha256"]), mounts=(gate.source_mount(source), gate.Mount(target="/archive", source=payload["archive"], kind="bind", readonly=True), gate.Mount(target="/harness", source=str(HERE), kind="bind", readonly=True), gate.Mount(target="/evidence", source=str(native), kind="bind"), gate.Mount(target=gate.SCRATCH)), env=tuple(sorted(env.items())), labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", "P5-E2-WHOLE-PFILE-ATTRIBUTION-20261028"), (gate.LABEL_KEY + ".step", "diagnostic-only")))
    save(native / "launch-spec.json", {"command": spec.command, "mounts": [m.option() for m in spec.mounts], "environment": env, "uid": spec.user, "memory": gate.MEMORY_LIMIT, "network": "none", "pull": "never", "image": state, "CPU_flags_added": [], "acceptance": False})
    outcome, error = None, None
    try:
        outcome = gate.run_container(spec, native / "container.log", gate.PYTEST_TIMEOUT_S, echo=False)
    except BaseException as exc:
        error = {"class": type(exc).__name__, "message": str(exc)}
    held = False
    try:
        held = preflight() == prepared and image_state(payload["image_id"]) == state and sha(releasepath) == args.root_release_sha256 and sha(reviewpath) == review["sha256"]
    except BaseException as exc:
        error = error or {"class": type(exc).__name__, "message": str(exc)}
    result = read(native / "native-result.json") if (native / "native-result.json").is_file() else {}
    marker = outcome.result if outcome and isinstance(outcome.result, dict) else {}
    good = outcome is not None and outcome.exit_code == 0 and not outcome.timed_out and held and error is None and marker.get("native_result_sha256") == sha(native / "native-result.json") and result.get("status") == marker.get("status") == "WHOLE_PFILE_PROFILE_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE" and result.get("native_subprocess_launches") == 1 and result.get("source_head") == payload["source_head"]
    summary = {"status": "WHOLE_PFILE_PROFILE_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE" if good else "DIAGNOSTIC_REFUSED", "source_head": payload["source_head"], "source_archive_image_helpers_payload_release_review_before_after_exact": held, "error": error, "native": result, "container_exit": outcome.exit_code if outcome else None, "timed_out": outcome.timed_out if outcome else None, "bundle_sha256": prepared["bundle_sha256"], "acceptance": False, "timing_credit": 0}
    save(native / "host-result.json", summary)
    print(json.dumps(summary))
    return 0 if good else 3

if __name__ == "__main__":
    raise SystemExit(main())
