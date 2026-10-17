"""review-sec: scan the CONTENT of every layer of the saved image tar (read only, no extraction).

Reports real PEM/OpenSSH private-key blocks, and personal identifiers of the user or this PC.
Usage: python -I scan_content.py <image.tar>
"""
import gzip
import io
import json
import re
import sys
import tarfile

PRIVATE = re.compile(rb"-----BEGIN ([A-Z0-9 ]*)PRIVATE KEY-----\r?\n([A-Za-z0-9+/=]{40,})")
PERSONAL = [b"NSDAA", b"nsdaaa91", b"albalawin", b"C:\\Users", b"C:/Users", b"CRYPTO/", b"Desktop-"]
MAX_MEMBER = 64 * 1024 * 1024


def layers(outer):
    manifest = json.load(outer.extractfile("manifest.json"))
    for name in manifest[0]["Layers"]:
        yield name, outer.extractfile(name).read()


def main(path):
    hits = []
    with tarfile.open(path) as outer:
        for name, raw in layers(outer):
            data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            with tarfile.open(fileobj=io.BytesIO(data)) as layer:
                for member in layer:
                    if not member.isfile() or member.size > MAX_MEMBER:
                        continue
                    blob = layer.extractfile(member).read()
                    for m in PRIVATE.finditer(blob):
                        hits.append(("private-key", name[-20:], member.name, m.group(1).decode()))
                    for word in PERSONAL:
                        if word.lower() in blob.lower():
                            hits.append(("personal", name[-20:], member.name, word.decode()))
    for hit in hits:
        print(*hit, sep=" | ")
    print("total hits:", len(hits))


main(sys.argv[1])
