"""Planner check: two S3 listing reads of data.binance.vision (metadata only, no data file)."""
import re
import sys
import urllib.request

BASE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?prefix="


def listing(prefix):
    out, marker = [], ""
    while True:
        url = BASE + prefix + (f"&marker={marker}" if marker else "")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "p12-planner"}), timeout=30) as r:
            xml = r.read().decode("utf-8")
        keys = re.findall(r"<Key>([^<]+)</Key>.*?<LastModified>([^<]+)</LastModified>.*?<Size>(\d+)</Size>", xml, re.S)
        out += keys
        if "<IsTruncated>true</IsTruncated>" not in xml or not keys:
            return out
        marker = keys[-1][0]


for prefix in ("data/futures/um/monthly/klines/BTCUSDT/1m/", "data/futures/um/monthly/klines/SRMUSDT/1m/"):
    rows = listing(prefix)
    zips = [r for r in rows if r[0].endswith(".zip")]
    sums = [r for r in rows if r[0].endswith(".CHECKSUM")]
    print(prefix, "zips", len(zips), "MB", round(sum(int(r[2]) for r in zips) / 1e6, 1),
          "first", zips[0][0].rsplit("/", 1)[-1] if zips else None, "last", zips[-1][0].rsplit("/", 1)[-1] if zips else None,
          "checksum sizes", sorted({int(r[2]) for r in sums}))
    tail = zips[-6:]
    print("  tail sizes KB", [(r[0].rsplit("-", 2)[-2] + "-" + r[0].rsplit("-", 1)[-1][:2], int(r[2]) // 1024) for r in tail])
