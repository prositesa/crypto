"""SI9 route B step 3: build the product IMAGE for arm64 from a frozen detached worktree (build only).

Design: .cache/p6-full-closure/claude-si9-operating-inventory-20261109/CLAUDE_SI9_ROUTE_B_DESIGN_V2.json
section image.procedure 1-7. No image code is run, no test, no transport, no router act.
Every step is checked; the first failure stops with a nonzero exit and a record of what happened.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

os.environ["GIT_OPTIONAL_LOCKS"] = "0"  # identity probes never rewrite the index (run 1 measured cause)
HEAD = "c4cfe1240b2c5b312c74fb33971c76d1290e5776"
H8 = HEAD[:8]
CANON = Path("C:/Users/NSDAA/CRYPTO")
W = CANON / ".claude" / "worktrees" / f"run-si9b-image-{H8}"
WORK = CANON / ".cache" / "claude-85437152" / f"si9b-image-{H8}"
WHEELS_SRC = CANON / ".cache" / "claude-85437152" / "si9-context-3a37" / "wheels"
OUT_DIR = CANON / ".cache" / "router"
TAG = f"trader-vps:0.2.1-si9b-{H8}"
TAR = OUT_DIR / f"trader-vps-0.2.1-si9b-{H8}-arm64.tar"
UPLOAD = OUT_DIR / "si9b-upload-c4cfe124" / "trader-vps-si9b-arm64.tar"
RECORD_DIR = CANON / ".cache" / "p6-full-closure" / "claude-si9-operating-inventory-20261109" / "route-b" / "current-coherent-6a24" / "postserve-repair" / "r2" / "image-build"
RECORD = RECORD_DIR / "IMAGE_BUILD_RECORD.json"
REVIEWED_LAYER = "sha256:606321e1d77036d0a37a0405d7318a24e75403e6d2b93bb05fc756e977ad9c63"
BASE_REF = "python:3.14-slim-trixie@sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604"
WHEELS = {
    "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl": "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1",
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl": "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04",
    "pycparser-3.0-py3-none-any.whl": "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992",
    "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl": "c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af",
}
record: dict[str, object] = {
    "format": "root.si9-route-b-current-c4-image-build.v1",
    "run": 1,
    "historical_builder_run1": "Original8e attempt UNQUALIFIED; route-b/IMAGE_BUILD_RUN1_NOTE.txt retained unchanged",
    "head": HEAD,
    "tag": TAG,
    "scope": "BUILD ONLY (Root 2026-11-09 09:17 Q3 and 20:19): no image code run, no emulated test, no transport, "
    "no router act, no acceptance. Route B native controls remain OPEN and BLOCK full 5/6.",
    "steps": {},
}


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def run(args: list[str], cwd: Path | None = None, capture: bool = True) -> str:
    r = subprocess.run(args, cwd=cwd, capture_output=capture, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"{args[:4]} exit {r.returncode}: {(r.stderr or '')[-1500:]}")
    return r.stdout or ""


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def identity() -> dict[str, object]:
    status = run(["git", "-C", str(W), "status", "--porcelain", "--untracked-files=all"])
    files = run(["git", "-C", str(W), "ls-files", "-z"]).split("\0")
    index = (Path(run(["git", "-C", str(W), "rev-parse", "--git-dir"]).strip()) / "index")
    return {
        "head": run(["git", "-C", str(W), "rev-parse", "HEAD"]).strip(),
        "tree": run(["git", "-C", str(W), "rev-parse", "HEAD^{tree}"]).strip(),
        "status": status,
        "tracked": len([f for f in files if f]),
        "index_sha256": sha(index if index.is_absolute() else W / index),
        "index_content_equals_head": subprocess.run(["git", "-C", str(W), "diff-index", "--cached", "--quiet", "HEAD"]).returncode == 0,
    }


def save(stop: str | None = None) -> None:
    if stop:
        record["stop"] = stop
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False)
    RECORD.write_text(text + "\n", encoding="utf-8", newline="\n")
    log(f"record {RECORD} sha256 {hashlib.sha256((text + chr(10)).encode()).hexdigest()}")


def main() -> int:
    steps = record["steps"]
    assert isinstance(steps, dict)
    # 1 frozen detached worktree
    if not W.exists():
        run(["git", "-C", str(CANON), "worktree", "add", "--detach", str(W), HEAD])
    before = identity()
    if before["head"] != HEAD or before["status"] != "":
        save(f"W not clean at {HEAD}: {before}")
        return 3
    steps["1_frozen_w"] = {"path": str(W), "before": before}
    log(f"W {W} clean at {HEAD}")
    # 2 source census from git archive (exact blob bytes)
    if WORK.exists():
        save(f"work dir {WORK} already exists; refusing to overwrite")
        return 3
    (WORK / "context-input").mkdir(parents=True)
    archive = subprocess.run(["git", "-C", str(W), "archive", "--format=tar", HEAD], capture_output=True, check=True).stdout
    files: dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
        for m in tf.getmembers():
            if m.isfile():
                data = tf.extractfile(m).read()  # type: ignore[union-attr]
                dest = WORK / "context-input" / m.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                if m.mode & 0o111:
                    os.chmod(dest, 0o755)
                files[m.name] = hashlib.sha256(data).hexdigest()
    tracked = sorted(f for f in run(["git", "-C", str(W), "ls-files", "-z"]).split("\0") if f)
    (WORK / "tracked.txt").write_text("\n".join(tracked) + "\n", encoding="utf-8", newline="\n")
    missing = sorted(set(tracked) - set(files))
    inventory = WORK / "context-inventory.json"
    inventory.write_text(json.dumps({"files": dict(sorted(files.items())), "head": HEAD}, indent=2) + "\n", encoding="utf-8", newline="\n")
    steps["2_source_census"] = {"archive_files": len(files), "tracked": len(tracked), "tracked_not_in_archive": missing[:20],
                                "inventory_sha256": sha(inventory)}
    log(f"census {len(files)} files, tracked {len(tracked)}, missing {len(missing)}")
    # 3 wheelhouse (retained, no download)
    (WORK / "wheels").mkdir()
    got = {}
    for name, digest in WHEELS.items():
        shutil.copy2(WHEELS_SRC / name, WORK / "wheels" / name)
        got[name] = sha(WORK / "wheels" / name)
        if got[name] != digest:
            steps["3_wheels"] = got
            save(f"wheel {name} sha256 {got[name]} != {digest}")
            return 3
    steps["3_wheels"] = got
    # 4 context from the frozen tool
    tool = W / "scripts" / "deploy" / "build_image_context.py"
    out = run([sys.executable, "-I", str(tool), "--source", str(WORK / "context-input"), "--inventory", str(inventory),
               "--wheelhouse", str(WORK / "wheels"), "--output", str(WORK / "context"), "--platform", "manylinux_2_41_aarch64"], cwd=W)
    manifest = WORK / "context" / "context-manifest.json"
    steps["4_context"] = {"tool_sha256": sha(tool), "stdout_tail": out[-400:], "context_manifest_sha256": sha(manifest),
                          "context_files": sorted(p.name for p in (WORK / "context").iterdir())}
    log("context built")
    # 5 preconditions
    platforms = run(["docker", "buildx", "ls"])
    if "linux/arm64" not in platforms:
        save("buildx has no linux/arm64")
        return 3
    free = shutil.disk_usage(str(CANON)).free
    steps["5_preconditions"] = {"buildx_arm64": True, "free_bytes": free}
    if free < 5 * 1024**3:
        save(f"free disk {free} < 5 GiB")
        return 3
    # 6 build (BUILD steps only; no test)
    t0 = time.time()
    build = subprocess.run(["docker", "buildx", "build", "--platform", "linux/arm64", "--provenance=false", "--sbom=false",
                            "--load", "-t", TAG, str(WORK / "context")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    (WORK / "build.log").write_text((build.stdout or "") + (build.stderr or ""), encoding="utf-8", newline="\n")
    steps["6_build"] = {"exit": build.returncode, "seconds": round(time.time() - t0, 1), "log": str(WORK / "build.log"),
                        "log_sha256": sha(WORK / "build.log")}
    if build.returncode != 0:
        save("buildx build failed; see build.log")
        return 3
    inspect = json.loads(run(["docker", "image", "inspect", TAG]))[0]
    layers = inspect["RootFS"]["Layers"]
    steps["6_build"].update({"image_id": inspect["Id"], "architecture": inspect["Architecture"], "os": inspect["Os"],
                             "layers": layers, "entrypoint": inspect["Config"].get("Entrypoint"),
                             "volumes": sorted((inspect["Config"].get("Volumes") or {}).keys())})
    if inspect["Architecture"] != "arm64" or len(layers) < 5 or layers[4] != REVIEWED_LAYER:
        save(f"STOP (design Q2): arch {inspect['Architecture']}, first RUN layer {layers[4] if len(layers) > 4 else None} != reviewed {REVIEWED_LAYER}")
        return 4
    log("image built; reviewed package layer present")
    # 7 export
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if TAR.exists():
        save(f"{TAR} already exists; refusing to overwrite")
        return 3
    run(["docker", "save", TAG, "-o", str(TAR)])
    digest, size = sha(TAR), TAR.stat().st_size
    UPLOAD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TAR, UPLOAD)
    if sha(UPLOAD) != digest:
        save("upload copy differs")
        return 3
    steps["7_export"] = {"tar": str(TAR), "sha256": digest, "bytes": size, "R8": digest[:8], "upload_copy": str(UPLOAD)}
    after = identity()
    record["w_after"] = after
    record["w_unchanged"] = after == before
    if after != before:
        save("W changed during the build")
        return 3
    record["result"] = "BUILT (static only; no acceptance)"
    save()
    log(f"DONE {TAG} {digest} {size}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # noqa: BLE001 - recorded, then nonzero
        save(f"EXCEPTION {type(error).__name__}: {error}")
        sys.exit(2)
