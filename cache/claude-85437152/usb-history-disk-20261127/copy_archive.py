"""Copy the history archives from /data/archive to /history/archive (resumable, never deletes).

Each file is copied to a temporary name and renamed; a file already present with the same size and
mtime is skipped. Coin-margined history (data/futures/cm) is not copied (COIN-M-REMOVED-20261127).
Refuses unless /history is the marked USB disk larger than 1 TB.

Memory: the copy must not fill the container's page cache (memory.high throttles every process in
the cgroup, the live recorders included; measured 2026-11-27: 17,744 'high' events during the first
pass). So the source pages are dropped right after each file, the written pages are flushed in
batches of 256 MiB and dropped, and the copy pauses whenever memory.current comes near memory.high.
"""
import mmap
import os
import sys
import time

SRC = "/data/archive"
DST = "/history/archive"
PARTS = ("data", "bybit", "okx", "kraken", "public-dvol", "manifests")
SKIP = ("data/futures/cm",)
MARK = "/history/.trader-history-disk"
UUID = "adcca550-41ca-4759-9cad-2a608faec3b5"
CG = "/sys/fs/cgroup/"
BATCH = 256 * 2**20
CHUNK = 8 * 2**20
DROP = os.POSIX_FADV_DONTNEED


def guard() -> None:
    with open(MARK, encoding="ascii") as f:
        if f.read().strip() != UUID:
            sys.exit("REFUSED: history disk marker differs")
    st = os.statvfs("/history")
    if st.f_blocks * st.f_frsize < 10**12:
        sys.exit("REFUSED: /history is not the large USB disk")
    if os.stat("/history").st_dev in (os.stat("/").st_dev, os.stat("/data").st_dev):
        sys.exit("REFUSED: /history is not a separate filesystem")


def cg_int(name: str) -> int:
    try:
        with open(CG + name, encoding="ascii") as f:
            v = f.read().strip()
        return int(v) if v.isdigit() else 0
    except OSError:
        return 0


def flush(batch: list[str]) -> None:
    os.sync()
    batch.clear()


_last_high = [None]


def meminfo_kib(key: str) -> int:
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith(key + ":"):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def high_events() -> int:
    try:
        with open(CG + "memory.events", encoding="ascii") as f:
            for line in f:
                k, _, v = line.partition(" ")
                if k == "high":
                    return int(v)
    except (OSError, ValueError):
        pass
    return 0


def wait_for_memory(log) -> None:
    """Back off while dirty data waits for the slow USB disk, or while the cgroup keeps hitting
    memory.high (each 'high' event is reclaim throttling for every process in the container)."""
    while meminfo_kib("Dirty") + meminfo_kib("Writeback") > 512 * 1024:
        time.sleep(5)
    # memory.high events are NOT a back-off signal: measured 2026-11-27 with no copy running, the
    # container already logs about 131 'high' events a minute (page cache sits at memory.high).
    _last_high[0] = high_events()


ALIGN = 4096
_buf = mmap.mmap(-1, CHUNK)  # page-aligned buffer, as O_DIRECT requires


def copy_one(s: str, tmp: str) -> int:
    """Copy with O_DIRECT on both sides, so the copy adds no page cache to the container (every
    cached page counts against memory.high, which throttles the live recorders too; measured
    2026-11-27: 131 'high' events a minute without the copy, 336 with a cached copy). The last
    partial block is written padded and the file is truncated to the exact size."""
    n = 0
    fi = os.open(s, os.O_RDONLY | os.O_DIRECT)
    try:
        fo = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_DIRECT, 0o644)
        try:
            view = memoryview(_buf)
            while True:
                got = os.readv(fi, [view])
                if got <= 0:
                    break
                n += got
                if got % ALIGN:
                    padded = got + (ALIGN - got % ALIGN)
                    _buf[got:padded] = bytes(padded - got)
                    os.write(fo, view[:padded])
                    break
                os.write(fo, view[:got])
            os.ftruncate(fo, n)
        finally:
            view.release()
            os.close(fo)
    finally:
        os.close(fi)
    st = os.stat(s)
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    return n


def main() -> None:
    guard()
    log = open("/history/copy-archive.log", "a", encoding="utf-8")
    copied = skipped = nbytes = pending = 0
    batch: list[str] = []
    t0 = last = time.monotonic()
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
                n = copy_one(s, tmp)
                if n != ss.st_size:
                    os.unlink(tmp)
                    continue  # the source changed while copying; a later pass takes it
                os.replace(tmp, d)
                batch.append(d)
                copied += 1
                nbytes += n
                pending += n
                if pending >= BATCH or len(batch) >= 2000:
                    flush(batch)
                    pending = 0
                    wait_for_memory(log)
                now = time.monotonic()
                if now - last > 60:
                    guard()
                    rate = nbytes / max(now - t0, 1) / 2**20
                    print(f"{time.strftime('%F %T')} copied {copied} skipped {skipped} {nbytes / 2**30:.1f} GiB {rate:.0f} MiB/s memcur {cg_int('memory.current') / 2**30:.1f} GiB at {rel}", file=log, flush=True)
                    last = now
    flush(batch)
    print(f"{time.strftime('%F %T')} DONE copied {copied} skipped {skipped} {nbytes / 2**30:.1f} GiB", file=log, flush=True)


if __name__ == "__main__":
    main()
