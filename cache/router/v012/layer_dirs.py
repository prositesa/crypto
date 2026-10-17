"""Read-only: owner, mode and type of the StrictModes path entries in every layer of a docker save tar.

Usage: python -I layer_dirs.py <tar>
Prints, per layer, the tar entries for "", etc, etc/ssh, etc/ssh/authorized_keys, etc/ssh/keys,
home/trader and data (with and without a trailing slash and a leading "./").
"""

import gzip
import io
import json
import sys
import tarfile

WANTED = {"", ".", "etc", "etc/ssh", "etc/ssh/authorized_keys", "etc/ssh/keys", "home/trader", "data",
          "usr/bin/tini", "usr/bin/dumb-init"}


def norm(name):
    name = name.strip("/")
    if name.startswith("./"):
        name = name[2:]
    return name.rstrip("/")


path = sys.argv[1]
with tarfile.open(path) as outer:
    manifest = json.load(outer.extractfile("manifest.json"))
    for layer in manifest[0]["Layers"]:
        raw = outer.extractfile(layer).read()
        data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        with tarfile.open(fileobj=io.BytesIO(data)) as inner:
            rows = []
            for m in inner.getmembers():
                n = norm(m.name)
                if n in WANTED or n.startswith("etc/ssh/.wh") or n.startswith(".wh"):
                    kind = "dir" if m.isdir() else ("link" if m.issym() else "file")
                    rows.append(f"    {m.name!r:40} {kind:4} {m.uid}:{m.gid} {m.mode:04o}")
        print(f"layer {layer[-16:]}: {len(rows)} matching entries")
        for r in rows:
            print(r)
