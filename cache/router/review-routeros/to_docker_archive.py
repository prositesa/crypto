"""Fallback for RouterOS (reviewer "routeros"): rewrite a `docker save` archive of the containerd
image store (OCI layout + manifest.json, gzip layers under blobs/sha256/) into the classic
docker-archive layout that skopeo writes (`skopeo copy docker-archive:a docker-archive:b`):
<config-hex>.json, one UNCOMPRESSED <diff-id-hex>.tar per layer, manifest.json, repositories.
Standard library only; nothing is downloaded. Each layer's sha256 is checked against the
diff_id of the image config while it is written.

usage: python -I to_docker_archive.py IN.tar OUT.tar REPO:TAG
"""

import gzip
import hashlib
import io
import json
import sys
import tarfile


def main(src: str, dst: str, repo_tag: str) -> None:
    repo, tag = repo_tag.rsplit(":", 1)
    with tarfile.open(src, "r:") as tin:
        manifest = json.load(tin.extractfile("manifest.json"))
        if len(manifest) != 1:
            raise SystemExit(f"expected one image, found {len(manifest)}")
        entry = manifest[0]
        config_bytes = tin.extractfile(entry["Config"]).read()
        config = json.loads(config_bytes)
        diff_ids = config["rootfs"]["diff_ids"]
        if len(diff_ids) != len(entry["Layers"]):
            raise SystemExit("layer count differs from the config's diff_ids")
        config_hex = hashlib.sha256(config_bytes).hexdigest()
        names = []
        with tarfile.open(dst, "w:", format=tarfile.PAX_FORMAT) as tout:

            def add_bytes(name: str, data: bytes) -> None:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o644
                tout.addfile(info, io.BytesIO(data))

            add_bytes(f"{config_hex}.json", config_bytes)
            for blob, diff_id in zip(entry["Layers"], diff_ids):
                hexid = diff_id.split(":", 1)[1]
                tmp = io.BytesIO()
                digest = hashlib.sha256()
                with gzip.GzipFile(fileobj=tin.extractfile(blob)) as raw:
                    while chunk := raw.read(1 << 20):
                        digest.update(chunk)
                        tmp.write(chunk)
                if digest.hexdigest() != hexid:
                    raise SystemExit(f"layer {blob}: sha256 {digest.hexdigest()} != {hexid}")
                info = tarfile.TarInfo(f"{hexid}.tar")
                info.size = tmp.tell()
                info.mode = 0o644
                tmp.seek(0)
                tout.addfile(info, tmp)
                names.append(f"{hexid}.tar")
                print(f"layer {hexid[:12]} ok, {info.size} bytes uncompressed")
            add_bytes(
                "manifest.json",
                json.dumps([{"Config": f"{config_hex}.json", "RepoTags": [repo_tag],
                             "Layers": names}]).encode(),
            )
            add_bytes("repositories",
                      json.dumps({repo: {tag: diff_ids[-1].split(":", 1)[1]}}).encode())
    print(f"wrote {dst}; config sha256:{config_hex}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
