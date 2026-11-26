"""Copy the history archives from /data/archive to /history/archive (resumable, never deletes).

Each file is copied to a temporary name, fsynced, then renamed; a file already present with the
same size and mtime is skipped. Coin-margined history (data/futures/cm) is not copied
(COIN-M-REMOVED-20261127). Refuses unless /history is the marked USB disk larger than 1 TB.
"""
import os
import shutil
import sys
import time

SRC = "/data/archive"
DST = "/history/archive"
PARTS = ("data", "bybit", "okx", "kraken", "public-dvol", "manifests")
SKIP = ("data/futures/cm",)
MARK = "/history/.trader-history-disk"
UUID = "adcca550-41ca-4759-9cad-2a608faec3b5"


def guard() -> None:
    with open(MARK, encoding="ascii") as f:
        if f.read().strip() != UUID:
            sys.exit("REFUSED: history disk marker differs")
    st = os.statvfs("/history")
    if st.f_blocks * st.f_frsize < 10**12:
        sys.exit("REFUSED: /history is not the large USB disk")
    if os.stat("/history").st_dev in (os.stat("/").st_dev, os.stat("/data").st_dev):
        sys.exit("REFUSED: /history is not a separate filesystem")


def main() -> None:
    guard()
    log = open("/history/copy-archive.log", "a", encoding="utf-8")
    copied = skipped = nbytes = 0
    t0 = time.monotonic()
    last = t0
    for part in PARTS:
        for root, dirs, files in os.walk(os.path.join(SRC, part)):
            rel = os.path.relpath(root, SRC)
            dirs[:] = sorted(d for d in dirs if os.path.join(rel, d) not in SKIP)
            os.makedirs(os.path.join(DST, rel), exist_ok=True)
            for name in sorted(files):
                if name.startswith(".copy-tmp-"):
                    continue
                s = os.path.join(root, name)
                d = os.path.join(DST, rel, name)
                try:
                    ss = os.stat(s)
                except FileNotFoundError:
                    continue
                if os.path.exists(d):
                    ds = os.stat(d)
                    if ds.st_size == ss.st_size and int(ds.st_mtime) == int(ss.st_mtime):
                        skipped += 1
                        continue
                tmp = os.path.join(DST, rel, ".copy-tmp-" + name)
                shutil.copyfile(s, tmp)
                shutil.copystat(s, tmp)
                with open(tmp, "rb") as f:
                    os.fsync(f.fileno())
                os.replace(tmp, d)
                copied += 1
                nbytes += ss.st_size
                now = time.monotonic()
                if now - last > 60:
                    guard()
                    rate = nbytes / max(now - t0, 1) / 2**20
                    print(f"{time.strftime('%F %T')} copied {copied} skipped {skipped} {nbytes / 2**30:.1f} GiB {rate:.0f} MiB/s at {rel}", file=log, flush=True)
                    last = now
    print(f"{time.strftime('%F %T')} DONE copied {copied} skipped {skipped} {nbytes / 2**30:.1f} GiB", file=log, flush=True)


if __name__ == "__main__":
    main()
