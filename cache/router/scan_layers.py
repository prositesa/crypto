"""Read-only scan of the docker save tar: format facts and any key material in any layer."""

import fnmatch
import gzip
import io
import json
import sys
import tarfile

SUSPICIOUS = ("ssh_host_*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "id_ecdsa*", "authorized_keys")
# Debian ships public CA certificates as *.pem under these directories; they are not secrets.
PUBLIC_DIRS = ("etc/ssl/certs/", "usr/share/ca-certificates/", "usr/lib/ssl/", "usr/share/doc/",
               "usr/local/lib/python3.14/", "usr/lib/python3", "usr/share/nodejs/")

path = sys.argv[1]
with tarfile.open(path) as outer:
    manifest = json.load(outer.extractfile("manifest.json"))
    index = json.load(outer.extractfile("index.json"))
    print("index.json manifests:", [(m.get("mediaType"), m.get("platform")) for m in index["manifests"]])
    entry = manifest[0]
    print("manifest.json RepoTags:", entry.get("RepoTags"), "layers:", len(entry["Layers"]))
    config = json.load(outer.extractfile(entry["Config"]))
    print("config:", config["os"], config["architecture"], config.get("variant"),
          "entrypoint:", config["config"].get("Entrypoint"))
    hits = []
    for layer in entry["Layers"]:
        raw = outer.extractfile(layer).read()
        kind = "gzip" if raw[:2] == b"\x1f\x8b" else "plain tar"
        data = gzip.decompress(raw) if kind == "gzip" else raw
        with tarfile.open(fileobj=io.BytesIO(data)) as inner:
            members = inner.getmembers()
        names = [m.name for m in members]
        files = [m.name for m in members if not m.isdir()]
        print(f"layer {layer[-12:]} {kind} {len(raw)} bytes, {len(names)} entries")
        for name in files:
            base = name.rsplit("/", 1)[-1]
            if any(fnmatch.fnmatch(base, p) for p in SUSPICIOUS) and not name.startswith(PUBLIC_DIRS):
                hits.append(f"{layer[-12:]}: {name}")
    print("suspicious non-directory names:", hits if hits else "none")
