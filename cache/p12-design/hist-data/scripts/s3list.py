"""List keys and sizes under a prefix of the public data.binance.vision bucket (metadata only).

Reads only the S3 ListObjects XML (no data file is fetched). Paced to at most one request per
0.6 s. Usage:
  python -I s3list.py <prefix> <out.json> [--delim]
With --delim, returns CommonPrefixes (sub-folders); otherwise every key with its size.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
_last = [0.0]


def get(params: dict[str, str]) -> ET.Element:
    wait = 0.6 - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()
    url = BUCKET + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310
        return ET.fromstring(r.read())


def list_prefix(prefix: str, delim: bool) -> tuple[list[dict], list[str], int]:
    keys: list[dict] = []
    prefixes: list[str] = []
    marker = ""
    pages = 0
    while True:
        params = {"prefix": prefix}
        if delim:
            params["delimiter"] = "/"
        if marker:
            params["marker"] = marker
        root = get(params)
        pages += 1
        for c in root.findall(f"{NS}Contents"):
            keys.append(
                {
                    "k": c.findtext(f"{NS}Key"),
                    "s": int(c.findtext(f"{NS}Size") or 0),
                    "m": c.findtext(f"{NS}LastModified"),
                }
            )
        for p in root.findall(f"{NS}CommonPrefixes"):
            prefixes.append(p.findtext(f"{NS}Prefix"))
        truncated = (root.findtext(f"{NS}IsTruncated") or "false") == "true"
        if not truncated:
            break
        nm = root.findtext(f"{NS}NextMarker")
        if not nm:
            last_key = keys[-1]["k"] if keys else ""
            last_pre = prefixes[-1] if prefixes else ""
            nm = max(last_key, last_pre)
        marker = nm
    return keys, prefixes, pages


def main() -> None:
    prefix, out = sys.argv[1], sys.argv[2]
    delim = "--delim" in sys.argv
    keys, prefixes, pages = list_prefix(prefix, delim)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"prefix": prefix, "pages": pages, "keys": keys, "prefixes": prefixes}, f)
    print(f"{prefix}: {len(keys)} keys, {len(prefixes)} prefixes, {pages} pages, "
          f"{sum(k['s'] for k in keys) / 1e9:.3f} GB")


if __name__ == "__main__":
    main()
