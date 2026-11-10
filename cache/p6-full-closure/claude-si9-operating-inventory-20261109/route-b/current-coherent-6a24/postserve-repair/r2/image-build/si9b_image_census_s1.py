"""SI9 route B: STATIC census of the built product IMAGE trader-vps:0.2.1-si9b-c4cfe124 (arm64).

Design: CLAUDE_SI9_ROUTE_B_DESIGN_V2.json, section image.static_census. Static readers only: the saved
docker archive is read with tarfile/gzip/json/hashlib; no image code is run, loaded, imported or emulated
(no docker, no QEMU, no pip). The laptop-side readers scripts/router_test_image.py and
scripts/container_checks.py are imported from the FROZEN worktree (read only; no bytecode is read from or
written to it) and their sha256 are recorded. A FAIL stays FAIL; an ambiguous or unreadable rule is
UNMEASURED, never PASS. Output: IMAGE_STATIC_CENSUS.json next to this file (canonical JSON); its canonical
home is .cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/.

usage: C:/Python314/python.exe -I <this file>
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
HEAD = "c4cfe1240b2c5b312c74fb33971c76d1290e5776"
TREE = "7deefb69097a09ec8c79a5ffb958519db9667591"
W = CANON / ".claude" / "worktrees" / "run-si9b-image-c4cfe124"
INVENTORY = CANON / ".cache" / "p6-full-closure" / "claude-si9-operating-inventory-20261109"
ROUTE_B = INVENTORY / "route-b"
DESIGN = INVENTORY / "CLAUDE_SI9_ROUTE_B_DESIGN_V2.json"
DESIGN_SHA256 = "3c4372301d85c697b1ba679916eecf4c4557d27b058fef6510df2c1b9766f821"
RECORD = ROUTE_B / "current-coherent-6a24" / "postserve-repair" / "r2" / "image-build" / "IMAGE_BUILD_RECORD.json"
RECORD_SHA256 = "e78fb4cacf235403b55eb6645b020740431cc687e5e744bae7bcbaf58b05d22c"
TAR = CANON / ".cache" / "router" / "trader-vps-0.2.1-si9b-c4cfe124-arm64.tar"
TAR_SHA256 = "9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c"
TAR_BYTES = 168741376
UPLOAD = CANON / ".cache" / "router" / "si9b-upload-c4cfe124" / "trader-vps-si9b-arm64.tar"
CONTEXT = CANON / ".cache" / "claude-85437152" / "si9b-image-c4cfe124" / "context"
KAT_FIXTURE = W / "tests" / "fixtures" / "vault" / "linux_vault_v1.json"
KAT_SHA256 = "e96062b023ee2f976f43f5dd4fd906833ed610d29945b494761d192d5f4b8447"
REVIEWED_LAYER = "sha256:606321e1d77036d0a37a0405d7318a24e75403e6d2b93bb05fc756e977ad9c63"
REVIEWED_INDEX = 4
OUTPUT = Path(__file__).resolve().parent / "IMAGE_STATIC_CENSUS.json"
READERS = {
    "scripts.router_test_image": "scripts/router_test_image.py",
    "scripts.container_checks": "scripts/container_checks.py",
    "deploy.router.release_manifest": "deploy/router/release_manifest.py",
    "scripts.deploy.build_image_context": "scripts/deploy/build_image_context.py",
    "scripts.deploy.build_sbox_bootstrap": "scripts/deploy/build_sbox_bootstrap.py",
}
# Dockerfile literals (deploy/router/Dockerfile at c4cfe1240 == context/Dockerfile, sha256 bbe6a7b0...).
ENTRYPOINT = ["/usr/local/sbin/trader-vps-entrypoint"]
VOLUMES = ["/data", "/etc/ssh/keys", "/home/ai", "/home/brn", "/home/trader"]
HEALTHCHECK = {
    "Test": ["CMD", "/usr/local/bin/trader-vps-health"],
    "Interval": 10_000_000_000,
    "Timeout": 5_000_000_000,
    "Retries": 3,
}
STOPSIGNAL = "SIGTERM"
LABELS = {
    "org.opencontainers.image.title": "trader-vps",
    "org.opencontainers.image.version": "0.2.1",
    "org.opencontainers.image.description": "Private SSH box (Debian 13, Python 3.14, Node.js) for the MikroTik router",
    "org.opencontainers.image.base.name": "docker.io/library/python:3.14-slim-trixie",
    "org.opencontainers.image.base.digest": "sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604",
}
AI_ROWS = (
    ("claude", 1101), ("agy", 1102), ("codex", 1103), ("grok", 1104),
    ("copilot", 1105), ("kimi", 1106), ("vibe", 1107), ("ollama", 1109),
)  # fmt: skip
SBOX_ROOT = "opt/sbox-bootstrap"
SITE = "opt/sbox-bootstrap/venv/lib/python3.14/site-packages"
KEEP = frozenset({"etc/passwd", "etc/group"})
CHUNK = 1 << 20


def sha_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            h.update(block)
            size += len(block)
    return h.hexdigest(), size


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


# ---------------------------------------------------------------- frozen worktree identity (read only)
def w_identity() -> dict[str, object]:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # a status probe never rewrites the index

    def git(*args: str, allowed: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
        # CENSUS-S1 (Root 2026-11-09 22:37): the return code is checked BEFORE stdout is used; a git
        # failure is INFRA, never an empty/clean observation.
        done = subprocess.run(["git", "-C", str(W), *args], capture_output=True, text=True, encoding="utf-8", env=env)
        if done.returncode not in allowed:
            raise RuntimeError(f"INFRA git {args[0]} exit {done.returncode}")
        return done

    git_dir = Path(git("rev-parse", "--git-dir").stdout.strip())
    index = git_dir if git_dir.is_absolute() else W / git_dir
    files = [f for f in git("ls-files", "-z").stdout.split(chr(0)) if f]
    equal = git("diff-index", "--cached", "--quiet", "HEAD", allowed=(0, 1)).returncode  # 0 equal, 1 dirty, >1 INFRA
    return {
        "head": git("rev-parse", "HEAD").stdout.strip(),
        "tree": git("rev-parse", "HEAD^{tree}").stdout.strip(),
        "status": git("status", "--porcelain", "--untracked-files=all").stdout,
        "tracked": len(files),
        "index_sha256": sha_file(index / "index")[0],
        "index_content_equals_head": equal == 0,
    }


# ---------------------------------------------------------------- reuse of the frozen static readers
def import_readers() -> tuple[object, object, object, dict[str, dict[str, str]]]:
    for name in ("scripts", "deploy"):
        if name in sys.modules:
            raise RuntimeError(f"module {name} already imported before the frozen readers")
    sys.dont_write_bytecode = True  # never write __pycache__ into the frozen worktree
    sys.pycache_prefix = tempfile.mkdtemp(prefix="si9b-census-nopyc-")  # never read its stale .pyc either
    sys.path.insert(0, str(W))
    import deploy.router.release_manifest as rm  # noqa: PLC0415 -- frozen laptop-side reader, not image code
    import scripts.container_checks as cc  # noqa: PLC0415
    import scripts.router_test_image as rti  # noqa: PLC0415

    origins: dict[str, dict[str, str]] = {}
    for module, relative in READERS.items():
        loaded = sys.modules[module]
        origin = Path(str(loaded.__file__)).resolve()
        expected = (W / relative).resolve()
        if origin != expected:
            raise RuntimeError(f"{module} imported from {origin}, not the frozen worktree {expected}")
        origins[module] = {"path": relative, "sha256": sha_file(origin)[0]}
    return rti, cc, rm, origins


# ---------------------------------------------------------------- layer reading
class ScanReader:
    """Forward reader over a decoded layer: sha256 (diff_id), byte count and needle offsets."""

    def __init__(self, raw: object, needles: tuple[bytes, ...]) -> None:
        self.raw = raw
        self.digest = hashlib.sha256()
        self.size = 0
        self.needles = needles
        self.overlap = max(len(n) for n in needles) - 1
        self.tail = b""
        self.hits: list[tuple[bytes, int]] = []

    def read(self, size: int = -1, /) -> bytes:
        data = self.raw.read(size)  # type: ignore[attr-defined]
        if data:
            self.digest.update(data)
            body = self.tail + data
            base = self.size - len(self.tail)
            for needle in self.needles:
                start = body.find(needle)
                while start != -1:
                    absolute = base + start
                    if (needle, absolute) not in self.hits:
                        self.hits.append((needle, absolute))
                    start = body.find(needle, start + 1)
            self.size += len(data)
            self.tail = body[-self.overlap :] if self.overlap else b""
        return data

    def drain(self) -> str:
        while self.read(CHUNK):
            pass
        return "sha256:" + self.digest.hexdigest()


@dataclass(frozen=True, slots=True)
class Node:
    kind: str  # file | dir | symlink | hardlink | char | block | fifo | other
    mode: int
    uid: int
    gid: int
    size: int
    sha256: str | None
    link: str
    layer: int
    xattrs: tuple[str, ...]
    data: bytes | None = None


def kind_of(m: tarfile.TarInfo) -> str:
    if m.isreg():
        return "file"
    if m.isdir():
        return "dir"
    if m.issym():
        return "symlink"
    if m.islnk():
        return "hardlink"
    if m.ischr():
        return "char"
    if m.isblk():
        return "block"
    if m.isfifo():
        return "fifo"
    return "other"


def ancestors(path: str) -> list[str]:
    parts = path.split("/")
    return ["/".join(parts[:k]) for k in range(1, len(parts))]


def apply_layer(
    lower: dict[str, Node], removed: set[str], opaque: set[str], added: dict[str, Node]
) -> dict[str, Node]:
    """OCI layer semantics: whiteouts and opaque markers remove LOWER entries, then the layer's own
    entries apply; a non-directory entry replaces a lower directory together with its subtree."""

    def gone(path: str) -> bool:
        if "" in opaque or path in removed:
            return True
        return any(a in removed or a in opaque for a in ancestors(path))

    replaced = {p for p, n in added.items() if n.kind != "dir"}
    result = {
        p: n
        for p, n in lower.items()
        if not gone(p) and not any(a in replaced for a in ancestors(p))
    }
    result.update(added)
    return result


@dataclass
class LayerFacts:
    index: int
    blob: str
    blob_size_ok: bool
    blob_digest_ok: bool
    diff_id_expected: str
    diff_id_found: str
    entries: int
    whiteouts: list[str]
    opaque: list[str]
    setid_entries: list[str]
    ssh_host_entries: list[str]
    kat_hits: list[str]
    kept: dict[str, bytes]


def read_layers(
    rti: object, tin: tarfile.TarFile, descriptors: list[dict[str, object]], diff_ids: list[str], needle: bytes
) -> tuple[dict[str, Node], list[LayerFacts], dict[int, dict[str, Node]]]:
    merged: dict[str, Node] = {}
    facts: list[LayerFacts] = []
    snapshots: dict[int, dict[str, Node]] = {}
    for index, (descriptor, diff_id) in enumerate(zip(descriptors, diff_ids, strict=True)):
        name = rti.blob_path(descriptor["digest"])  # type: ignore[attr-defined]
        blob, unzipped = rti._layer_stream(tin, name)  # type: ignore[attr-defined]  # noqa: SLF001
        scan = ScanReader(unzipped, (needle,))
        removed: set[str] = set()
        opaque: set[str] = set()
        added: dict[str, Node] = {}
        spans: list[tuple[int, int, str]] = []
        setid: list[str] = []
        ssh_host: list[str] = []
        count = 0
        with unzipped:
            with tarfile.open(fileobj=scan, mode="r|") as layer:  # type: ignore[arg-type]
                for m in layer:
                    count += 1
                    path = rti._normal(m.name)  # type: ignore[attr-defined]  # noqa: SLF001
                    spans.append((m.offset, m.offset_data + m.size, path))
                    directory, _, base = path.rpartition("/")
                    if base == rti.OPAQUE:  # type: ignore[attr-defined]
                        opaque.add(directory)
                        continue
                    if base.startswith(rti.WHITEOUT):  # type: ignore[attr-defined]
                        target = f"{directory}/{base[len(rti.WHITEOUT) :]}".lstrip("/")  # type: ignore[attr-defined]
                        removed.add(target)
                        if target.startswith("etc/ssh/ssh_host_"):
                            ssh_host.append(f".wh. {target}")
                        continue
                    if path.startswith("etc/ssh/ssh_host_"):
                        ssh_host.append(path)
                    kind = kind_of(m)
                    xattrs = tuple(sorted(k for k in m.pax_headers if k.startswith("SCHILY.xattr.")))
                    digest: str | None = None
                    data: bytes | None = None
                    size = m.size
                    link = ""
                    if kind == "file":
                        content = layer.extractfile(m)
                        h = hashlib.sha256()
                        parts: list[bytes] = []
                        while content is not None and (block := content.read(CHUNK)):
                            h.update(block)
                            if path in KEEP:
                                parts.append(block)
                        digest = h.hexdigest()
                        data = b"".join(parts) if path in KEEP else None
                    elif kind == "hardlink":
                        link = rti._normal(m.linkname)  # type: ignore[attr-defined]  # noqa: SLF001
                        target_node = added.get(link) or merged.get(link)
                        if target_node is not None:
                            digest, size, data = target_node.sha256, target_node.size, target_node.data
                    elif kind == "symlink":
                        link = m.linkname
                    mode = m.mode & 0o7777
                    if kind in {"file", "hardlink"} and mode & 0o6000:
                        setid.append(f"{oct(mode)} {path}")
                    added[path] = Node(kind, mode, m.uid, m.gid, size, digest, link, index, xattrs, data)
            found = scan.drain()
        blob_digest = blob.drain()
        hits = []
        for _needle, offset in scan.hits:
            owner = next((p for start, end, p in spans if start <= offset < end), "<outside any member>")
            hits.append(f"offset {offset} in {owner}")
        merged = apply_layer(merged, removed, opaque, added)
        if index == REVIEWED_INDEX:
            snapshots[index] = dict(merged)
        facts.append(
            LayerFacts(
                index=index,
                blob=str(descriptor["digest"]),
                blob_size_ok=blob.size == descriptor.get("size"),
                blob_digest_ok=blob_digest == descriptor["digest"],
                diff_id_expected=diff_id,
                diff_id_found=found,
                entries=count,
                whiteouts=sorted(removed),
                opaque=sorted(opaque),
                setid_entries=setid,
                ssh_host_entries=ssh_host,
                kat_hits=hits,
                kept={p: n.data for p, n in added.items() if p in KEEP and n.data is not None},
            )
        )
    return merged, facts, snapshots


# ---------------------------------------------------------------- census
class Census:
    def __init__(self) -> None:
        self.checks: list[dict[str, object]] = []

    def add(self, name: str, result: str, detail: str, *, design: bool = True, data: object = None) -> None:
        if result not in {"PASS", "FAIL", "UNMEASURED"}:
            raise ValueError(result)
        row: dict[str, object] = {"name": name, "result": result, "detail": detail, "design": design}
        if data is not None:
            row["data"] = data
        self.checks.append(row)

    def guarded(self, name: str, function, *, design: bool = True) -> None:  # noqa: ANN001
        try:
            function()
        except Exception as error:  # noqa: BLE001 -- an unreadable rule is UNMEASURED, never PASS
            self.add(name, "UNMEASURED", f"reader error {type(error).__name__}: {str(error)[:300]}", design=design)


def b64_sha(data_sha_hex: str) -> str:
    return "sha256=" + base64.urlsafe_b64encode(bytes.fromhex(data_sha_hex)).rstrip(b"=").decode("ascii")


def expected_account_rows(dockerfile: bytes) -> tuple[list[str], list[str], str]:
    text = dockerfile.decode("utf-8")
    loop = re.findall(r"for row in ((?:[a-z]+:\d+ ?)+); do", text)
    parsed = tuple((n, int(u)) for n, u in (r.split(":") for r in loop[0].split())) if len(loop) == 1 else ()
    note = "AI rows from the Dockerfile loop equal the literal rows" if parsed == AI_ROWS else (
        f"Dockerfile loop rows {parsed!r} differ from the literal rows {AI_ROWS!r}"
    )
    nologin = "/usr/sbin/nologin"
    passwd = [
        f"core:x:1001:1001::/home/core:{nologin}",
        f"portal:x:1002:1002::/home/portal:{nologin}",
        "deploy:x:1003:1003::/home/deploy:/bin/sh",
        f"attestd:x:1120:1120::/home/attestd:{nologin}",
    ]
    group = [
        "core:x:1001:",
        "portal:x:1002:",
        "deploy:x:1003:",
        "coresock:x:1004:core,portal,deploy",
        "supctl:x:1005:deploy",
        "brainrun:x:1110:" + ",".join(["attestd", "core"] + [f"{p}-{n}" for n, _ in AI_ROWS for p in ("ai", "brn")]),
        "attestd:x:1120:",
    ]
    for name, uid in AI_ROWS:
        runner = uid + 30
        passwd.append(f"ai-{name}:x:{uid}:{uid}::/home/ai/{name}:{nologin}")
        passwd.append(f"brn-{name}:x:{runner}:{runner}::/home/brn/{name}:{nologin}")
        group.append(f"ai-{name}:x:{uid}:")
        group.append(f"brn-{name}:x:{runner}:")
    for name, uid in (("sbox", 1010), ("sbgk", 1011), ("bench", 1210)):
        passwd.append(f"{name}:x:{uid}:{uid}::/:{nologin}")
        group.append(f"{name}:x:{uid}:")
    return passwd, group, note


def rows_check(
    census: Census, name: str, path: str, reviewed: dict[str, Node], layer4: LayerFacts, final: dict[str, Node],
    later: list[str], note: str, parse_ok: bool,
) -> None:
    own = layer4.kept.get(path)
    snap = reviewed.get(path)
    end = final.get(path)
    if own is None or snap is None or snap.data is None or end is None or end.data is None:
        census.add(name, "FAIL", f"/{path} is missing in the reviewed layer {REVIEWED_INDEX} or the merged view")
        return
    if snap.data != own:
        census.add(name, "FAIL", f"merged /{path} after layer {REVIEWED_INDEX} differs from that layer's own entry")
        return
    if not parse_ok:
        census.add(name, "UNMEASURED", f"expected later rows not derivable: {note}")
        return
    base_rows = own.decode("utf-8").splitlines()
    expected = own + "".join(row + "\n" for row in later).encode("utf-8")
    observed_rows = end.data.decode("utf-8").splitlines()
    data = {
        "reviewed_layer_rows": len(base_rows),
        "reviewed_layer_last_row": base_rows[-1] if base_rows else "",
        "reviewed_layer_sha256": hashlib.sha256(own).hexdigest(),
        "later_rows_expected": len(later),
        "final_rows": len(observed_rows),
        "final_sha256": hashlib.sha256(end.data).hexdigest(),
        "final_layer": end.layer,
        "final_mode": oct(end.mode),
    }
    if end.data == expected:
        census.add(
            name, "PASS",
            f"/{path}: the {len(base_rows)} rows of layer {REVIEWED_INDEX} (606321e1) byte-equal and in order, then "
            f"exactly the {len(later)} Dockerfile rows in command order, nothing else; {note}",
            data=data,
        )  # fmt: skip
        return
    exp_rows = expected.decode("utf-8").splitlines()
    first = next(
        (i for i, (a, b) in enumerate(zip(exp_rows, observed_rows, strict=False)) if a != b),
        min(len(exp_rows), len(observed_rows)),
    )
    data["first_difference_row"] = first
    data["expected_row"] = exp_rows[first] if first < len(exp_rows) else "<end>"
    data["observed_row"] = observed_rows[first] if first < len(observed_rows) else "<end>"
    data["trailing_newline_expected_observed"] = [expected.endswith(b"\n"), end.data.endswith(b"\n")]
    census.add(name, "FAIL", f"/{path} differs from reviewed rows + Dockerfile rows at row {first}", data=data)


def main() -> int:  # noqa: C901, PLR0915 -- one linear census
    started = time.monotonic()
    census = Census()
    out: dict[str, object] = {
        "format": "claude.si9-route-b-image-static-census.v1",
        "scope": (
            "STATIC ONLY (design V2 image.static_census): the saved docker archive is read with tarfile/gzip/json/"
            "hashlib; no image code run, loaded, imported or emulated; no docker, QEMU or pip. Not acceptance: "
            "Route B native controls remain OPEN."
        ),
        "head": HEAD,
        "tag": "trader-vps:0.2.1-si9b-c4cfe124",
    }
    producer = Path(__file__).resolve()
    out["producer"] = {"name": producer.name, "sha256": sha_file(producer)[0]}
    w_before = w_identity()

    # inputs pinned
    design_sha, record_sha = sha_file(DESIGN)[0], sha_file(RECORD)[0]
    record = json.loads(RECORD.read_bytes())
    kat_sha = sha_file(KAT_FIXTURE)[0]
    kat_doc = json.loads(KAT_FIXTURE.read_bytes())
    kat_text = kat_doc["tvk1"]["text"]
    needle = kat_text.encode("ascii")
    out["inputs"] = {
        "design": {"path": str(DESIGN), "sha256": design_sha, "pinned": DESIGN_SHA256},
        "record": {"path": str(RECORD), "sha256": record_sha, "pinned": RECORD_SHA256},
        "tar": str(TAR),
        "context": str(CONTEXT),
        "kat_fixture": {
            "path": str(KAT_FIXTURE), "sha256": kat_sha, "pinned": KAT_SHA256,
            "classification": kat_doc.get("classification"), "tvk1_text_length": len(kat_text),
            "tvk1_text_sha256": hashlib.sha256(needle).hexdigest(),
        },
    }  # fmt: skip
    pins_ok = design_sha == DESIGN_SHA256 and record_sha == RECORD_SHA256 and kat_sha == KAT_SHA256
    census.add(
        "inputs_pinned", "PASS" if pins_ok else "FAIL",
        "design, build record and KAT fixture bytes equal their pinned sha256" if pins_ok else
        f"pinned input changed: design {design_sha[:8]}, record {record_sha[:8]}, kat {kat_sha[:8]}",
        design=False,
    )  # fmt: skip

    rti, cc, rm, origins = import_readers()
    out["readers"] = origins

    # 1 tar sha256 and size (one pass, also the raw KAT scan of the outer archive bytes)
    raw_hits: list[int] = []

    def tar_identity() -> None:
        h = hashlib.sha256()
        size, tail = 0, b""
        with TAR.open("rb") as f:
            while block := f.read(CHUNK):
                h.update(block)
                body = tail + block
                at = body.find(needle)
                while at != -1:
                    raw_hits.append(size - len(tail) + at)
                    at = body.find(needle, at + 1)
                tail = body[-(len(needle) - 1) :]
                size += len(block)
        export = record["steps"]["7_export"]
        ok = (
            h.hexdigest() == TAR_SHA256 == export["sha256"]
            and size == TAR_BYTES == export["bytes"]
            and export["R8"] == TAR_SHA256[:8]
        )
        census.add(
            "tar_sha256_size", "PASS" if ok else "FAIL",
            f"tar sha256 {h.hexdigest()[:16]}... size {size}; record {export['sha256'][:16]}... {export['bytes']}, R8 "
            f"{export['R8']}",
            data={"sha256": h.hexdigest(), "bytes": size},
        )  # fmt: skip

    census.guarded("tar_sha256_size", tar_identity)

    def upload_copy() -> None:
        digest, size = sha_file(UPLOAD)
        ok = digest == TAR_SHA256 and size == TAR_BYTES
        census.add(
            "upload_copy_identical", "PASS" if ok else "FAIL",
            f"si9b-upload copy sha256 {digest[:16]}... size {size} {'equals' if ok else 'differs from'} the tar",
            design=False,
        )  # fmt: skip

    census.guarded("upload_copy_identical", upload_copy, design=False)

    tin = tarfile.open(TAR, "r:")  # noqa: SIM115
    try:
        index = json.loads(rti._open_member(tin, "index.json").read())  # noqa: SLF001
        manifest_digest = index["manifests"][0]["digest"]
        manifest = json.loads(rti.read_blob(tin, manifest_digest))
        config_digest = manifest["config"]["digest"]
        config_bytes = rti.read_blob(tin, config_digest)
        config = json.loads(config_bytes)
        docker = json.loads(rti._open_member(tin, "manifest.json").read())  # noqa: SLF001
        cfg = config.get("config", {})
        out["image"] = {"manifest_digest": manifest_digest, "config_digest": config_digest}

        # 2 manifest and config platform (OCI chain bound by digests; docker manifest.json agrees)
        build = record["steps"]["6_build"]
        layer_paths = [rti.blob_path(layer["digest"]) for layer in manifest["layers"]]
        chain_ok = (
            len(index["manifests"]) == 1
            and index["manifests"][0]["mediaType"] == rti.MANIFEST_TYPE
            and manifest_digest == build["image_id"]
            and manifest.get("mediaType") == rti.MANIFEST_TYPE
            and manifest["config"]["mediaType"] == rti.CONFIG_TYPE
            and isinstance(docker, list) and len(docker) == 1
            and docker[0].get("Config") == rti.blob_path(config_digest)
            and docker[0].get("Layers") == layer_paths
            and docker[0].get("RepoTags") == [out["tag"]]
            and all(layer.get("mediaType") == rti.LAYER_TYPE for layer in manifest["layers"])
        )  # fmt: skip
        platform_ok = config.get("architecture") == "arm64" and config.get("os") == "linux" and "variant" not in config
        record_ok = build["architecture"] == "arm64" and build["os"] == "linux"
        ok = chain_ok and platform_ok and record_ok
        census.add(
            "manifest_config_platform", "PASS" if ok else "FAIL",
            f"index -> manifest {manifest_digest[7:19]} -> config {config_digest[7:19]} bound by sha256 (read_blob); "
            f"docker manifest.json agrees: {chain_ok}; config {config.get('os')}/{config.get('architecture')} "
            f"variant {config.get('variant')}; record arm64/linux: {record_ok}",
        )  # fmt: skip

        # existing strict reader (container_checks.scan_image_archive) over the same archive, exact KAT needle
        scan_existing: dict[str, object] = {}

        def existing_reader() -> None:
            try:
                result = cc.scan_image_archive(TAR, manifest_digest, (needle,))
            except cc.ControlError as error:
                scan_existing["refused"] = str(error)
                census.add(
                    "oci_binding_existing_reader", "UNMEASURED",
                    f"container_checks.scan_image_archive refused: {error}", design=False,
                )  # fmt: skip
                return
            scan_existing.update(result)
            ok = result.get("complete") is True and result.get("config_bound") is True
            census.add(
                "oci_binding_existing_reader", "PASS" if ok else "FAIL",
                f"container_checks.scan_image_archive (strict index/manifest/config/layer binding, every blob and "
                f"decoded layer byte scanned): {result}",
                design=False,
            )  # fmt: skip

        census.guarded("oci_binding_existing_reader", existing_reader, design=False)

        # 3 config fields
        census.add(
            "config_entrypoint", "PASS" if cfg.get("Entrypoint") == ENTRYPOINT == build["entrypoint"] else "FAIL",
            f"Entrypoint {cfg.get('Entrypoint')}; Cmd {cfg.get('Cmd')}",
        )  # fmt: skip
        env = cfg.get("Env") or []
        names = [item.partition("=")[0] for item in env]
        trader = [n for n in names if n.startswith("TRADER_")]
        env_ok = bool(names) and len(set(names)) == len(names) and not trader and all("=" in e for e in env)
        census.add(
            "config_env_names", "PASS" if env_ok else "FAIL",
            f"Env names {names}; TRADER_* names {trader}; duplicates {len(names) - len(set(names))}",
        )  # fmt: skip
        vols = sorted((cfg.get("Volumes") or {}).keys())
        vol_ok = vols == VOLUMES == sorted(build["volumes"]) and all(v == {} for v in cfg["Volumes"].values())
        census.add("config_volumes", "PASS" if vol_ok else "FAIL", f"Volumes {vols}")
        census.add(
            "config_healthcheck", "PASS" if cfg.get("Healthcheck") == HEALTHCHECK else "FAIL",
            f"Healthcheck {cfg.get('Healthcheck')}",
        )  # fmt: skip
        census.add(
            "config_stopsignal", "PASS" if cfg.get("StopSignal") == STOPSIGNAL else "FAIL",
            f"StopSignal {cfg.get('StopSignal')}",
        )  # fmt: skip
        census.add(
            "config_labels", "PASS" if cfg.get("Labels") == LABELS else "FAIL",
            f"Labels equal the Dockerfile LABEL set ({len(LABELS)} keys): {cfg.get('Labels') == LABELS}",
            data={"labels": cfg.get("Labels")},
        )  # fmt: skip

        # 4 layers: diff_ids, merged view
        diff_ids = config["rootfs"]["diff_ids"]
        merged, facts, snapshots = read_layers(rti, tin, manifest["layers"], diff_ids, needle)
    finally:
        tin.close()

    bad = [
        f"layer {f.index}: blob digest {f.blob_digest_ok} size {f.blob_size_ok} diff_id "
        f"{f.diff_id_found == f.diff_id_expected}"
        for f in facts
        if not (f.blob_digest_ok and f.blob_size_ok and f.diff_id_found == f.diff_id_expected)
    ]
    reviewed_ok = len(diff_ids) > REVIEWED_INDEX and diff_ids[REVIEWED_INDEX] == REVIEWED_LAYER
    record_layers_ok = diff_ids == record["steps"]["6_build"]["layers"]
    ok = (
        config["rootfs"]["type"] == "layers"
        and len(diff_ids) == len(manifest["layers"]) == len(facts)
        and not bad and reviewed_ok and record_layers_ok
    )  # fmt: skip
    census.add(
        "diff_ids", "PASS" if ok else "FAIL",
        f"{len(facts)} layers: every gzip blob equals its descriptor sha256/size and every decoded tar equals its "
        f"config diff_id ({'none differ' if not bad else bad}); diff_ids[{REVIEWED_INDEX}] is the reviewed 606321e1: "
        f"{reviewed_ok}; diff_ids equal the record's layers: {record_layers_ok}",
        data={"layers": [{"blob": f.blob, "diff_id": f.diff_id_found, "entries": f.entries} for f in facts]},
    )  # fmt: skip

    # 5 context inputs, then every _context_baked path in the merged view
    def context_and_baked() -> None:
        files = cc._context_tree(CONTEXT)  # noqa: SLF001 -- reuse the audited context reader (no links/extras)
        cm_bytes = files["context-manifest.json"]
        cm = json.loads(cm_bytes)
        listed = cm["files"]
        drift = sorted(
            n for n in files if n != "context-manifest.json"
            and (n not in listed or listed[n]["sha256"] != hashlib.sha256(files[n]).hexdigest()
                 or listed[n]["size"] != len(files[n]))
        ) + sorted(n for n in listed if n not in files)  # fmt: skip
        step4 = record["steps"]["4_context"]
        top = sorted({n.split("/")[0] for n in files})
        wheels_ok = all(
            hashlib.sha256(files["safe-box-wheels/" + n]).hexdigest() == s for n, s in record["steps"]["3_wheels"].items()
        ) and len([n for n in files if n.startswith("safe-box-wheels/") and n.endswith(".whl")]) == 4
        dockerfile_ok = files["Dockerfile"] == (W / "deploy" / "router" / "Dockerfile").read_bytes()
        context_ok = (
            not drift
            and hashlib.sha256(cm_bytes).hexdigest() == step4["context_manifest_sha256"]
            and top == step4["context_files"]
            and wheels_ok and dockerfile_ok
        )  # fmt: skip
        census.add(
            "context_inputs", "PASS" if context_ok else "FAIL",
            f"{len(files)} context files read by container_checks._context_tree; each equals its context-manifest.json "
            f"sha256/size (drift {drift}); manifest sha256 equals the record; names equal the record: "
            f"{top == step4['context_files']}; 4 wheels equal the record: {wheels_ok}; Dockerfile equals the frozen "
            f"deploy/router/Dockerfile: {dockerfile_ok}",
            design=False,
        )  # fmt: skip
        baked = cc._context_baked(files)  # noqa: SLF001 -- the design's closed COPY census
        rows = {}
        failed = []
        for path, expected in baked.items():
            node = merged.get(path.lstrip("/"))
            observed = None if node is None or node.kind != "file" else node.sha256
            rows[path] = {
                "context_sha256": expected,
                "image_sha256": observed,
                "mode": None if node is None else oct(node.mode),
                "owner": None if node is None else f"{node.uid}:{node.gid}",
                "layer": None if node is None else node.layer,
            }
            if observed != expected:
                failed.append(path)
        census.add(
            "baked_paths_merged_view", "PASS" if baked and not failed else "FAIL",
            f"{len(baked)} _context_baked paths; merged-view regular file bytes equal the context sha256 for "
            f"{len(baked) - len(failed)}; differing or missing {failed}",
            data=rows,
        )  # fmt: skip
        sbox_and_site(files)

    def sbox_and_site(files: dict[str, bytes]) -> None:
        # /opt/sbox-bootstrap modes
        under = {p: n for p, n in merged.items() if p == SBOX_ROOT or p.startswith(SBOX_ROOT + "/")}
        python_re = re.compile(re.escape(SBOX_ROOT) + r"/venv/bin/python[^/]*")
        violations, pythons, symlinks = [], [], []
        dirs = regular = 0
        for path, node in sorted(under.items()):
            if node.kind == "dir":
                dirs += 1
                if node.mode != 0o555:
                    violations.append(f"dir {oct(node.mode)} /{path}")
            elif node.kind in {"file", "hardlink"}:
                regular += 1
                want = 0o555 if python_re.fullmatch(path) else 0o444
                if python_re.fullmatch(path):
                    pythons.append(f"/{path} {oct(node.mode)} {node.kind}")
                if node.mode != want:
                    violations.append(f"{node.kind} {oct(node.mode)} /{path} (want {oct(want)})")
            elif node.kind == "symlink":
                symlinks.append(f"/{path} -> {node.link}")
                if python_re.fullmatch(path):
                    violations.append(f"venv python is a symlink /{path} -> {node.link}")
            else:
                violations.append(f"{node.kind} /{path}")
        has_python = any(p.startswith(f"/{SBOX_ROOT}/venv/bin/python ") for p in pythons)
        ok = bool(under) and not violations and has_python
        census.add(
            "sbox_bootstrap_modes", "PASS" if ok else "FAIL",
            f"/{SBOX_ROOT}: {dirs} dirs all 0555, {regular} regular files 0444 except venv/bin/python* 0555 "
            f"({len(pythons)}); violations {len(violations)}; symlinks (no mode rule) {symlinks}",
            data={"violations": violations[:40], "pythons": pythons, "symlinks": symlinks},
        )  # fmt: skip

        # site-packages bytes against the wheels' RECORD hashes
        site_files = {p: n for p, n in merged.items() if p.startswith(SITE + "/") and n.kind in {"file", "hardlink"}}
        covered: set[str] = set()

        def record_check(name: str, wheel_names: list[str], *, design: bool) -> None:
            per: dict[str, object] = {}
            problems: list[str] = []
            for wheel_name in wheel_names:
                data = files[wheel_name]
                contents = rm.wheel_contents(data)
                records = [n for n in contents if n.endswith(".dist-info/RECORD") and n.count("/") == 1]
                if len(records) != 1:
                    problems.append(f"{wheel_name}: RECORD count {len(records)}")
                    continue
                rm._wheel_record(contents, records[0].rsplit("/", 1)[0])  # noqa: SLF001 -- wheel is self-consistent
                rows = list(csv.reader(io.StringIO(contents[records[0]].decode("utf-8")), strict=True))
                hashed = equal = 0
                for row in rows:
                    path, hash_field, size_field = row
                    covered.add(f"{SITE}/{path}")
                    if not hash_field:
                        if path != records[0]:
                            problems.append(f"{wheel_name}: unhashed row {path}")
                        continue
                    hashed += 1
                    if ".data/" in path or path.startswith("/") or ".." in path.split("/"):
                        problems.append(f"{wheel_name}: row outside site-packages {path}")
                        continue
                    node = site_files.get(f"{SITE}/{path}")
                    if node is None or node.sha256 is None:
                        problems.append(f"missing /{SITE}/{path}")
                    elif b64_sha(node.sha256) != hash_field or str(node.size) != size_field:
                        problems.append(f"bytes differ /{SITE}/{path}")
                    else:
                        equal += 1
                per[wheel_name.rsplit("/", 1)[-1]] = {"record_rows": len(rows), "hashed": hashed, "equal": equal}
            census.add(
                name, "PASS" if per and not problems and len(per) == len(wheel_names) else "FAIL",
                f"installed bytes under /{SITE} equal the RECORD sha256 and size of {len(per)} wheel(s): "
                + "; ".join(f"{k.split('-')[0]} {v['equal']}/{v['hashed']}" for k, v in per.items())
                + f"; problems {problems[:20]}",
                design=design, data=per,
            )  # fmt: skip

        safebox = sorted(n for n in files if n.startswith("safe-box-wheels/") and n.endswith(".whl"))
        census.guarded("site_packages_wheel_records", lambda: record_check("site_packages_wheel_records", safebox, design=True))
        bootstrap = sorted(n for n in files if n.startswith("sbox-bootstrap/") and n.endswith(".whl"))
        census.guarded(
            "site_packages_bootstrap_wheel_record",
            lambda: record_check("site_packages_bootstrap_wheel_record", bootstrap, design=False),
            design=False,
        )
        unlisted = sorted(p[len(SITE) + 1 :] for p in site_files if p not in covered)
        out["site_packages_files_not_in_any_wheel_record"] = unlisted

    census.guarded("baked_paths_merged_view", context_and_baked)

    # 6 no ssh host key, anywhere: merged view and every layer's entries/whiteouts
    in_merged = sorted(p for p in merged if p.startswith("etc/ssh/ssh_host_"))
    in_layers = [f"layer {f.index}: {e}" for f in facts for e in f.ssh_host_entries]
    census.add(
        "no_ssh_host_keys", "PASS" if not in_merged and not in_layers else "FAIL",
        f"/etc/ssh/ssh_host_* in the merged view {in_merged}; entries or whiteouts in any layer {in_layers}; "
        f"/etc/ssh holds {sorted(p[8:] for p in merged if p.startswith('etc/ssh/'))}",
    )  # fmt: skip

    # 7 no setuid/setgid file (merged filesystem view, regular files; the runtime probe's rule)
    setid = sorted(f"{oct(n.mode)} /{p}" for p, n in merged.items() if n.kind in {"file", "hardlink"} and n.mode & 0o6000)
    setid_dirs = sorted(f"{oct(n.mode)} /{p}" for p, n in merged.items() if n.kind == "dir" and n.mode & 0o6000)
    shadowed = [f"layer {f.index}: {e}" for f in facts for e in f.setid_entries]
    caps = sorted(f"/{p}" for p, n in merged.items() if any("security.capability" in x for x in n.xattrs))
    census.add(
        "no_setuid_setgid_files", "PASS" if not setid else "FAIL",
        f"setuid/setgid regular files in the merged view: {setid}; (info) set-id directories {setid_dirs}; "
        f"(info) set-id entries inside layer tars, all shadowed unless listed above: {len(shadowed)}; (info) "
        f"security.capability xattrs: {caps}",
        data={"layer_setid_entries": shadowed},
    )  # fmt: skip

    # 8 no KAT tvk1 text: raw outer tar bytes, every decoded layer byte, plus the existing reader
    layer_hits = [f"layer {f.index}: {h}" for f in facts for h in f.kat_hits]
    existing = scan_existing.get("no_key_in_image")
    kat_ok = not raw_hits and not layer_hits and existing is True
    census.add(
        "no_kat_tvk1_text", "PASS" if kat_ok else ("FAIL" if raw_hits or layer_hits or existing is False else "UNMEASURED"),
        f"exact tvk1.text ({len(needle)} chars, sha256 {hashlib.sha256(needle).hexdigest()[:16]}...) of the KAT "
        f"fixture: raw archive hits {raw_hits[:10]}; decoded layer hits {layer_hits[:10]}; "
        f"container_checks.scan_image_archive no_key_in_image {existing}. The KAT master is the public sequential "
        f"00..1f pattern, so its raw/hex/base64 encodings are not KAT-specific; the design names the text.",
    )  # fmt: skip

    # 9 passwd / group rows
    def accounts() -> None:
        dockerfile = (CONTEXT / "Dockerfile").read_bytes()
        passwd_later, group_later, note = expected_account_rows(dockerfile)
        parse_ok = note.startswith("AI rows from the Dockerfile loop equal")
        layer4 = facts[REVIEWED_INDEX]
        reviewed = snapshots[REVIEWED_INDEX]
        rows_check(census, "passwd_rows", "etc/passwd", reviewed, layer4, merged, passwd_later, note, parse_ok)
        rows_check(census, "group_rows", "etc/group", reviewed, layer4, merged, group_later, note, parse_ok)

    census.guarded("passwd_group_rows", accounts)

    w_after = w_identity()
    rec_w = record["w_after"]
    same = w_before == w_after
    matches_record = all(w_after[k] == rec_w[k] for k in ("head", "tree", "status", "tracked", "index_sha256",
                                                          "index_content_equals_head"))  # fmt: skip
    w_ok = same and matches_record and w_after["head"] == HEAD and w_after["tree"] == TREE and w_after["status"] == ""
    census.add(
        "frozen_source_identity", "PASS" if w_ok else "FAIL",
        f"frozen worktree head {str(w_after['head'])[:9]} tree {str(w_after['tree'])[:8]} clean "
        f"{w_after['status'] == ''} tracked {w_after['tracked']} index {str(w_after['index_sha256'])[:8]}; "
        f"unchanged during the census: {same}; equals the build record's w_after: {matches_record}",
        design=False, data={"before": w_before, "after": w_after},
    )  # fmt: skip

    results = [c["result"] for c in census.checks]
    counts = {r: results.count(r) for r in ("PASS", "FAIL", "UNMEASURED")}
    if counts["FAIL"]:
        verdict = "CENSUS_RED"
    elif counts["UNMEASURED"]:
        verdict = "INCOMPLETE"
    else:
        verdict = "CENSUS_GREEN"
    out["checks"] = census.checks
    out["counts"] = counts
    out["verdict"] = verdict
    text = canonical(out)  # deterministic: no timing field, so a rerun on the same inputs gives the same bytes
    OUTPUT.write_bytes(text)
    seconds = round(time.monotonic() - started, 1)
    print(f"{verdict} {counts} {OUTPUT} sha256 {hashlib.sha256(text).hexdigest()} ({seconds} s)")
    for c in census.checks:
        print(f"{c['result']:10} {c['name']}: {str(c['detail'])[:220]}")
    return 0 if verdict == "CENSUS_GREEN" else 1


if __name__ == "__main__":
    sys.exit(main())
