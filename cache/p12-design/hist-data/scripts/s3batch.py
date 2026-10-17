"""List many data.binance.vision prefixes (metadata only), one JSON line per prefix.

Usage: python -I s3batch.py <prefixes.txt> <out.jsonl> [gap_seconds]
Resumable: prefixes already in out.jsonl are skipped.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    gap = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
    done = set()
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            done = {json.loads(line)["prefix"] for line in f if line.strip()}
    with open(src, encoding="utf-8") as f:
        prefixes = [p.strip() for p in f if p.strip() and p.strip() not in done]
    last = 0.0
    with open(out, "a", encoding="utf-8") as fo:
        for prefix in prefixes:
            files = []
            marker = ""
            while True:
                w = gap - (time.monotonic() - last)
                if w > 0:
                    time.sleep(w)
                last = time.monotonic()
                params = {"prefix": prefix}
                if marker:
                    params["marker"] = marker
                try:
                    with urllib.request.urlopen(BUCKET + "?" + urllib.parse.urlencode(params), timeout=60) as r:  # noqa: S310
                        root = ET.fromstring(r.read())
                except Exception as exc:  # noqa: BLE001
                    print("ERR", prefix, exc, flush=True)
                    time.sleep(10)
                    continue
                for c in root.findall(f"{NS}Contents"):
                    k = c.findtext(f"{NS}Key") or ""
                    if k.endswith(".zip"):
                        files.append([k.rsplit("/", 1)[-1], int(c.findtext(f"{NS}Size") or 0), c.findtext(f"{NS}LastModified")])
                if (root.findtext(f"{NS}IsTruncated") or "false") != "true":
                    break
                keys = [c.findtext(f"{NS}Key") for c in root.findall(f"{NS}Contents")]
                marker = keys[-1]
            fo.write(json.dumps({"prefix": prefix, "n": len(files), "bytes": sum(x[1] for x in files), "files": files}, ensure_ascii=False) + "\n")
            fo.flush()
    print("done", flush=True)


if __name__ == "__main__":
    main()
