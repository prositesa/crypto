"""Tests of mirror.py's LA-1 fixes against a fake archive in memory (no network) and a temporary ROOT."""

import calendar
import hashlib
import io
import json
import logging
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mirror  # noqa: E402

mirror.log.addHandler(logging.NullHandler())  # quiet unless a test asks with assertLogs

LM1 = "2026-09-01T03:00:00.000Z"
LM2 = "2026-10-05T03:00:00.000Z"


def monthly(symbol="BTCUSDT", month="2026-09", dataset="klines", venue="um"):
    return f"data/futures/{venue}/monthly/{dataset}/{symbol}/1m/{symbol}-1m-{month}.zip"


def daily(symbol="BTCUSDT", day="2026-09-01", dataset="klines", venue="um"):
    return f"data/futures/{venue}/daily/{dataset}/{symbol}/1m/{symbol}-1m-{day}.zip"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FakeArchive:
    """The S3 listing and the download host of data.binance.vision, in memory."""

    def __init__(self):
        self.objects = {}  # key -> (data, last_modified)
        self.checksums = {}  # key -> .CHECKSUM body, or an HTTP status to fail with
        self.served = {}  # key -> bytes served instead of the listed data (a corrupt download)
        self.gets = []
        self.listed = []
        self.errors = []  # closed by the test's cleanup

    def publish(self, key, data, lm=LM1, checksum=True):
        self.objects[key] = (data, lm)
        name = key.rsplit("/", 1)[-1]
        self.checksums[key] = f"{sha(data)}  {name}\n".encode() if checksum is True else checksum

    def zip_gets(self, key):
        return self.gets.count(mirror.GET_URL + key)

    def urlopen(self, req, timeout=None):
        url = req.full_url
        self.gets.append(url)
        path = url.removeprefix(mirror.GET_URL)
        if path.endswith(".CHECKSUM"):
            body = self.checksums.get(path.removesuffix(".CHECKSUM"), 404)
        else:
            body = self.served.get(path, self.objects.get(path, (404,))[0])
        if body is None or isinstance(body, int):
            self.errors.append(urllib.error.HTTPError(url, body or 404, "fake", {}, io.BytesIO()))
            raise self.errors[-1]
        return io.BytesIO(body)

    def s3_list(self, prefix, delimiter="/"):
        self.listed.append(prefix)
        prefixes, objects = set(), []
        for key, (data, lm) in self.objects.items():
            if key.startswith(prefix):
                rest = key[len(prefix):]
                if delimiter in rest:
                    prefixes.add(prefix + rest.split(delimiter)[0] + delimiter)
                else:
                    objects.append((key, len(data), lm))
        return sorted(prefixes), sorted(objects)


class MirrorCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "archive"
        self.root.mkdir()
        self.net = FakeArchive()
        self.addCleanup(lambda: [error.close() for error in self.net.errors])
        for target, name, value in (
            (mirror, "ROOT", self.root),
            (mirror, "s3_list", self.net.s3_list),
            (mirror.urllib.request, "urlopen", self.net.urlopen),
            (mirror.time, "sleep", lambda seconds: None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def manifests(self):
        return self.root / "manifests"

    def write_manifest(self, rows, summary=None):
        """A manifest and a matching summary written directly (as an earlier version or a test wants)."""
        self.manifests().mkdir(parents=True, exist_ok=True)
        data = mirror.rows_text(rows)
        (self.manifests() / "stage1.tsv").write_bytes(data)
        if summary is None:
            summary = {"stage": "1", "rows": len(rows), "files": len(rows), "sha256": sha(data)}
        (self.manifests() / "stage1.summary.json").write_text(json.dumps(summary))

    def put(self, key, data=b"x", mark=None):
        """A file already on disk, with an optional .ok mark text."""
        dest = self.root / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        if mark is not None:
            dest.with_name(dest.name + ".ok").write_text(mark)
        return dest


class ManifestTests(MirrorCase):
    """(b) atomic manifest, row count and sha256 in the summary, refusal on a mismatch."""

    def test_manifest_written_atomically_with_count_and_sha(self):
        for i, symbol in enumerate(("BTCUSDT", "ETHUSDT", "BTCUSD_PERP")):
            venue = "cm" if symbol.endswith("PERP") else "um"
            self.net.publish(monthly(symbol, venue=venue), f"zip {i}".encode())
        with mock.patch.object(mirror, "fsync_dir", wraps=mirror.fsync_dir) as fsync_dir, \
                mock.patch.object(mirror.os, "fsync", wraps=os.fsync) as fsync:
            out = mirror.build_manifest("1")
        data = out.read_bytes()
        summary = json.loads((self.manifests() / "stage1.summary.json").read_text())
        self.assertEqual(summary["rows"], 3)
        self.assertEqual(summary["sha256"], sha(data))
        self.assertEqual(len(data.decode().splitlines()), 4)
        self.assertEqual([p.name for p in self.manifests().iterdir() if p.name.endswith(".tmp")], [])
        self.assertEqual(fsync_dir.call_args_list, [mock.call(self.manifests())] * 2)
        self.assertGreaterEqual(fsync.call_count, 2)
        self.assertEqual(len(mirror.read_manifest("1")), 3)

    def test_fetch_refuses_a_manifest_with_an_extra_row(self):
        self.net.publish(monthly(), b"a")
        mirror.build_manifest("1")
        with open(self.manifests() / "stage1.tsv", "a", encoding="utf-8") as f:
            f.write(f"{monthly('ETHUSDT')}\t1\t{LM1}\n")
        self.net.gets.clear()
        with self.assertRaises(mirror.ManifestError):
            mirror.fetch("1")
        self.assertEqual(self.net.gets, [])

    def test_fetch_refuses_a_manifest_changed_in_place(self):
        self.net.publish(monthly(), b"a")
        mirror.build_manifest("1")
        path = self.manifests() / "stage1.tsv"
        path.write_bytes(path.read_bytes().replace(b"2026-09-01T03", b"2026-09-01T04"))
        with self.assertRaises(mirror.ManifestError):
            mirror.fetch("1")
        self.assertEqual(self.net.gets, [])

    def test_fetch_refuses_a_torn_manifest_or_a_missing_summary(self):
        self.net.publish(monthly(), b"a")
        mirror.build_manifest("1")
        path = self.manifests() / "stage1.tsv"
        path.write_bytes(path.read_bytes()[:-5])
        with self.assertRaises(mirror.ManifestError):
            mirror.fetch("1")
        mirror.build_manifest("1")
        (self.manifests() / "stage1.summary.json").unlink()
        with self.assertRaises(mirror.ManifestError):
            mirror.fetch("1")
        self.assertEqual(self.net.gets, [])

    def test_first_version_summary_is_checked_then_upgraded(self):
        self.net.publish(monthly(), b"abc")
        rows = [(monthly(), 3, LM1)]
        self.write_manifest(rows, {"stage": "1", "files": 1, "bytes": 3, "gb": 0.0})
        counts = mirror.fetch("1")
        self.assertEqual(counts, {"ok": 1})
        summary = json.loads((self.manifests() / "stage1.summary.json").read_text())
        self.assertEqual(summary["rows"], 1)
        self.assertEqual(summary["sha256"], sha((self.manifests() / "stage1.tsv").read_bytes()))

    def test_first_version_summary_with_other_counts_is_refused(self):
        self.write_manifest([(monthly(), 3, LM1)], {"stage": "1", "files": 2, "bytes": 3})
        with self.assertRaises(mirror.ManifestError):
            mirror.fetch("1")


class CompleteAndRetryTests(MirrorCase):
    """(a) resume from the existing manifest; (c) .complete only when every row is ok or skip; .retry."""

    def test_fetch_resumes_from_the_existing_manifest_without_listing(self):
        for symbol in ("BTCUSDT", "ETHUSDT"):
            self.net.publish(monthly(symbol), symbol.encode())
        mirror.build_manifest("1")
        self.put(monthly("BTCUSDT"), b"BTCUSDT", f"{sha(b'BTCUSDT')} {LM1}\n")  # fetched before the cut
        with mock.patch.object(mirror, "s3_list", side_effect=AssertionError("re-listed")):
            counts = mirror.fetch("1")
        self.assertEqual(counts, {"skip": 1, "ok": 1})
        self.assertTrue((self.manifests() / "stage1.complete").exists())
        self.assertFalse((self.manifests() / "stage1.retry").exists())

    def test_complete_only_when_every_row_ok_and_failures_retried(self):
        for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
            self.net.publish(monthly(symbol), symbol.encode(), lm=LM2)
        self.net.served[monthly("ETHUSDT")] = b"ETHUSDX"  # same size, wrong bytes
        mirror.build_manifest("1")
        counts = mirror.fetch("1")
        self.assertEqual(counts, {"ok": 2, "failed": 1})
        self.assertFalse((self.manifests() / "stage1.complete").exists())
        retry = (self.manifests() / "stage1.retry").read_text().splitlines()
        self.assertEqual(retry, [mirror.HEADER, f"{monthly('ETHUSDT')}\t7\t{LM2}"])
        self.assertFalse((self.root / monthly("ETHUSDT")).exists())
        del self.net.served[monthly("ETHUSDT")]
        counts = mirror.fetch("1")
        self.assertEqual(counts, {"skip": 2, "ok": 1})
        self.assertTrue((self.manifests() / "stage1.complete").exists())
        self.assertFalse((self.manifests() / "stage1.retry").exists())

    def test_retry_rows_of_a_listing_run_are_added_next_time(self):
        old_day = daily(day="2026-08-31")
        self.net.publish(old_day, b"old day")
        self.net.served[old_day] = b"corrupt"
        counts = mirror.fetch("daily", [(old_day, 7, LM1)])
        self.assertEqual(counts, {"failed": 1})
        del self.net.served[old_day]
        counts = mirror.fetch("daily", [])  # the new listing no longer has that month
        self.assertEqual(counts, {"ok": 1})
        self.assertEqual((self.root / old_day).read_bytes(), b"old day")
        self.assertFalse((self.manifests() / "stagedaily.retry").exists())
        self.assertFalse((self.manifests() / "stagedaily.complete").exists())


class MarkTests(MirrorCase):
    """(d) the .ok mark holds the sha256 and the LastModified; a newer LastModified re-fetches."""

    def test_mark_holds_sha_and_last_modified(self):
        self.net.publish(monthly(), b"data")
        mirror.build_manifest("1")
        mirror.fetch("1")
        mark = (self.root / (monthly() + ".ok")).read_text()
        self.assertEqual(mark, f"{sha(b'data')} {LM1}\n")

    def test_same_last_modified_is_skipped_without_a_request(self):
        self.net.publish(monthly(), b"data")
        mirror.build_manifest("1")
        mirror.fetch("1")
        self.net.gets.clear()
        self.assertEqual(mirror.fetch("1"), {"skip": 1})
        self.assertEqual(self.net.gets, [])

    def test_newer_last_modified_is_fetched_and_verified_again(self):
        self.net.publish(monthly(), b"first")
        mirror.build_manifest("1")
        mirror.fetch("1")
        self.net.publish(monthly(), b"again", lm=LM2)  # re-published, same size
        mirror.build_manifest("1")
        self.assertEqual(mirror.fetch("1"), {"ok": 1})
        self.assertEqual((self.root / monthly()).read_bytes(), b"again")
        self.assertEqual((self.root / (monthly() + ".ok")).read_text(), f"{sha(b'again')} {LM2}\n")
        self.assertEqual(self.net.zip_gets(monthly()), 2)

    def test_newer_last_modified_failing_verification_keeps_old_file_and_retries(self):
        self.net.publish(monthly(), b"first")
        mirror.build_manifest("1")
        mirror.fetch("1")
        self.net.publish(monthly(), b"again", lm=LM2)
        self.net.served[monthly()] = b"wrong"
        mirror.build_manifest("1")
        self.assertEqual(mirror.fetch("1"), {"failed": 1})
        self.assertEqual((self.root / (monthly() + ".ok")).read_text(), f"{sha(b'first')} {LM1}\n")
        self.assertIn(monthly(), (self.manifests() / "stage1.retry").read_text())

    def test_first_version_mark_newer_than_the_listing_gets_its_last_modified(self):
        self.net.publish(monthly(), b"data")
        mirror.build_manifest("1")
        self.put(monthly(), b"data", sha(b"data") + "\n")
        self.assertEqual(mirror.fetch("1"), {"skip": 1})
        self.assertEqual((self.root / (monthly() + ".ok")).read_text(), f"{sha(b'data')} {LM1}\n")
        self.assertEqual(self.net.gets, [])

    def test_first_version_mark_older_than_the_listing_is_fetched_again(self):
        self.net.publish(monthly(), b"data", lm=LM2)
        mirror.build_manifest("1")
        dest = self.put(monthly(), b"data", sha(b"data") + "\n")
        before = calendar.timegm((2026, 10, 1, 0, 0, 0))
        os.utime(dest.with_name(dest.name + ".ok"), (before, before))
        self.assertEqual(mirror.fetch("1"), {"ok": 1})
        self.assertEqual(self.net.zip_gets(monthly()), 1)

    def test_no_checksum_mark_of_the_first_version_is_not_ok(self):
        self.net.publish(monthly(), b"data")
        mirror.build_manifest("1")
        self.put(monthly(), b"data", sha(b"data") + " NO_CHECKSUM\n")
        self.assertEqual(mirror.fetch("1"), {"ok": 1})
        self.assertEqual((self.root / (monthly() + ".ok")).read_text(), f"{sha(b'data')} {LM1}\n")


class QuarantineTests(MirrorCase):
    """(e) a missing .CHECKSUM puts the file in quarantine, never "ok"."""

    def test_missing_checksum_goes_to_quarantine(self):
        self.net.publish(monthly(), b"unverified", checksum=None)
        self.net.publish(monthly("ETHUSDT"), b"fine")
        mirror.build_manifest("1")
        with self.assertLogs("mirror", "ERROR") as logs:
            counts = mirror.fetch("1")
        self.assertEqual(counts, {"quarantine": 1, "ok": 1})
        dest = self.root / monthly()
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_name(dest.name + ".ok").exists())
        self.assertEqual(dest.with_name(dest.name + ".quarantine").read_bytes(), b"unverified")
        reason = dest.with_name(dest.name + ".quarantine.reason").read_text()
        self.assertIn("no .CHECKSUM (HTTP 404)", reason)
        self.assertIn(f" last_modified={LM1} ", reason)
        self.assertEqual(len(reason.splitlines()), 1)
        self.assertTrue(any("QUARANTINE" in line for line in logs.output))
        self.assertFalse((self.manifests() / "stage1.complete").exists())
        self.assertIn(monthly(), (self.manifests() / "stage1.retry").read_text())

    def test_quarantine_is_kept_without_a_new_download_and_cleared_by_a_checksum(self):
        self.net.publish(monthly(), b"unverified", checksum=None)
        mirror.build_manifest("1")
        mirror.fetch("1")
        self.net.gets.clear()
        self.assertEqual(mirror.fetch("1"), {"quarantine": 1})
        self.assertEqual(self.net.zip_gets(monthly()), 0)
        self.net.publish(monthly(), b"unverified")  # the .CHECKSUM appears
        self.assertEqual(mirror.fetch("1"), {"ok": 1})
        dest = self.root / monthly()
        self.assertEqual(dest.read_bytes(), b"unverified")
        self.assertFalse(dest.with_name(dest.name + ".quarantine").exists())
        self.assertFalse(dest.with_name(dest.name + ".quarantine.reason").exists())
        self.assertTrue((self.manifests() / "stage1.complete").exists())

    def test_unverified_file_of_the_first_version_moves_to_quarantine(self):
        self.net.publish(monthly(), b"unverified", checksum=None)
        mirror.build_manifest("1")
        dest = self.put(monthly(), b"unverified", sha(b"unverified") + " NO_CHECKSUM\n")
        self.assertEqual(mirror.fetch("1"), {"quarantine": 1})
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_name(dest.name + ".ok").exists())
        self.assertTrue(dest.with_name(dest.name + ".quarantine").exists())

    def test_other_checksum_errors_fail_without_quarantine(self):
        self.net.publish(monthly(), b"data", checksum=403)
        mirror.build_manifest("1")
        self.assertEqual(mirror.fetch("1"), {"failed": 1})
        self.assertEqual(list(self.root.rglob("*.quarantine")), [])


class KeyTests(MirrorCase):
    """(f) only keys of the expected shape that resolve under ROOT."""

    GOOD = [
        "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
        "data/futures/cm/daily/markPriceKlines/BTCUSD_251226/1m/BTCUSD_251226-1m-2026-10-01.zip",
        "data/futures/um/monthly/fundingRate/1000SHIBUSDT/1000SHIBUSDT-fundingRate-2026-09.zip",
        # Binance lists perpetuals named in Chinese; their archive keys keep the name (seen 2026-10-16)
        "data/futures/um/monthly/klines/币安人生USDT/1m/币安人生USDT-1m-2026-09.zip",
        "data/futures/um/monthly/klines/哈基米USDT/1m/哈基米USDT-1m-2026-09.zip",
    ]
    BAD = [
        "data/futures/um/monthly/klines/币安人生usdt/1m/币安人生usdt-1m-2026-09.zip",
        "data/futures/um/monthly/klines/币安人生USDT/1m/币安 人生USDT-1m-2026-09.zip",
        "data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
        "data/futures/um/monthly/klines/btcusdt/1m/btcusdt-1m-2026-09.zip",
        "data/futures/um/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-09.zip",
        "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip.CHECKSUM",
        "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip\n",
        "data/futures/um/monthly/klines/../../../../../etc/1m/x.zip",
        "data/futures/um/monthly/klines/BTCUSDT/1m/../x.zip",
        "/data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip",
    ]

    def test_url_of_percent_encodes_non_ascii_names(self):
        key = "data/futures/um/monthly/klines/币安人生USDT/1m/币安人生USDT-1m-2026-09.zip"
        url = mirror.url_of(key)
        self.assertTrue(url.isascii(), url)
        self.assertIn("/1m/", url)
        self.assertEqual(mirror.url_of("data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip"),
                         mirror.GET_URL + "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-09.zip")

    def test_key_shapes(self):
        for key in self.GOOD:
            self.assertEqual(mirror.dest_of(key), self.root / key, key)
        with self.assertLogs("mirror", "WARNING") as logs:
            for key in self.BAD:
                self.assertIsNone(mirror.dest_of(key), key)
        self.assertEqual(len(logs.output), len(self.BAD))

    def test_symlink_out_of_root_is_refused(self):
        outside = self.base / "outside"
        outside.mkdir()
        folder = self.root / "data/futures/um/monthly/klines"
        folder.mkdir(parents=True)
        (folder / "EVILUSDT").symlink_to(outside, target_is_directory=True)
        with self.assertLogs("mirror", "WARNING"):
            self.assertIsNone(mirror.dest_of("data/futures/um/monthly/klines/EVILUSDT/1m/EVILUSDT-1m-2026-09.zip"))

    def test_listing_skips_bad_keys_with_a_warning(self):
        self.net.publish(monthly(), b"good")
        self.net.publish("data/futures/um/monthly/klines/btcusdt/1m/btcusdt-1m-2026-09.zip", b"bad")
        with self.assertLogs("mirror", "WARNING") as logs:
            mirror.build_manifest("1")
        self.assertEqual([k for k, _, _ in mirror.read_manifest("1")], [monthly()])
        self.assertTrue(any("btcusdt" in line for line in logs.output))

    def test_fetch_skips_bad_rows_of_an_older_manifest(self):
        self.net.publish(monthly(), b"good")
        evil = "data/futures/um/monthly/klines/../../../../escape/1m/x.zip"
        self.net.objects[evil] = (b"evil", LM1)
        self.write_manifest([(monthly(), 4, LM1), (evil, 4, LM1)])
        with self.assertLogs("mirror", "WARNING"):
            counts = mirror.fetch("1")
        self.assertEqual(counts, {"invalid": 1, "ok": 1})
        self.assertFalse((self.base / "escape").exists())
        self.assertNotIn(mirror.GET_URL + evil, self.net.gets)


class DailyCleanupTests(MirrorCase):
    """(g) a verified monthly zip deletes that month's daily zips and marks of the same dataset and symbol."""

    def daily_files(self):
        return sorted(str(p.relative_to(self.root)) for p in (self.root / "data/futures/um/daily").rglob("*") if p.is_file())

    def test_verified_monthly_drops_that_months_daily_zips(self):
        self.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
        self.put(daily(day="2026-09-30"), b"d", f"{sha(b'd')} {LM1}\n")
        self.put(daily(day="2026-09-29") + ".part", b"half")
        keep = [
            daily(day="2026-10-01"),
            daily(symbol="ETHUSDT", day="2026-09-01"),
            daily(day="2026-09-01", dataset="markPriceKlines"),
        ]
        for key in keep:
            self.put(key, b"d", f"{sha(b'd')} {LM1}\n")
        self.net.publish(monthly(month="2026-09"), b"month")
        mirror.build_manifest("1")
        self.assertEqual(mirror.fetch("1"), {"ok": 1})
        self.assertEqual(self.daily_files(), sorted([k for k in keep] + [k + ".ok" for k in keep]))

    def test_failed_monthly_keeps_the_daily_zips(self):
        self.put(daily(day="2026-09-01"), b"d", f"{sha(b'd')} {LM1}\n")
        self.net.publish(monthly(month="2026-09"), b"month")
        self.net.served[monthly(month="2026-09")] = b"wrong"
        mirror.build_manifest("1")
        self.assertEqual(mirror.fetch("1"), {"failed": 1})
        self.assertTrue((self.root / daily(day="2026-09-01")).exists())

    def test_daily_rows_covered_by_a_verified_monthly_are_not_fetched(self):
        self.net.publish(monthly(month="2026-09"), b"month")
        mirror.build_manifest("1")
        mirror.fetch("1")
        for day in ("2026-09-01", "2026-10-01"):
            self.net.publish(daily(day=day), b"day")
        counts = mirror.fetch("daily", [(daily(day="2026-09-01"), 3, LM1), (daily(day="2026-10-01"), 3, LM1)])
        self.assertEqual(counts, {"covered": 1, "ok": 1})
        self.assertFalse((self.root / daily(day="2026-09-01")).exists())
        self.assertTrue((self.root / daily(day="2026-10-01")).exists())


class SyncTests(MirrorCase):
    """(a) the loop re-lists only completed stages; (h) the sync time."""

    NOW = time.gmtime(calendar.timegm((2026, 10, 16, 15, 30, 0)))

    def test_sync_time(self):
        self.assertEqual(mirror.SYNC_AT_UTC, (15, 30))
        day = calendar.timegm((2026, 10, 16, 0, 0, 0))
        self.assertEqual(mirror.next_sync(day + 10 * 3600), day + 15 * 3600 + 1800)
        self.assertEqual(mirror.next_sync(day + 15 * 3600 + 1800), day + 86_400 + 15 * 3600 + 1800)
        self.assertEqual(mirror.next_sync(day + 16 * 3600), day + 86_400 + 15 * 3600 + 1800)

    def test_sync_of_an_incomplete_stage_resumes_without_listing(self):
        self.net.publish(monthly(), b"data")
        self.net.served[monthly()] = b"bad!"
        mirror.build_manifest("1")
        self.net.listed.clear()
        with self.assertLogs("mirror", "WARNING") as logs:
            mirror.sync()
        self.assertEqual(self.net.listed, [])
        self.assertEqual(self.net.zip_gets(monthly()), 3)  # resumed (three tries), not re-listed
        self.assertFalse((self.manifests() / "stage1.complete").exists())
        self.assertTrue(any("still not complete" in line for line in logs.output))

    def test_sync_after_resume_completes_lists_again_and_fetches_daily(self):
        self.net.publish(monthly(month="2026-09"), b"month")
        mirror.build_manifest("1")
        for day in ("2026-09-30", "2026-10-15"):
            self.net.publish(daily(day=day), b"day")
        self.net.publish(monthly(month="2026-08"), b"older")  # appears in the next listing only
        self.net.listed.clear()
        with mock.patch.object(mirror.time, "gmtime", lambda *args: self.NOW):
            mirror.sync()
        self.assertTrue((self.manifests() / "stage1.complete").exists())
        self.assertIn("data/futures/um/monthly/klines/", self.net.listed)
        self.assertTrue((self.root / monthly(month="2026-08")).exists())
        self.assertFalse((self.root / daily(day="2026-09-30")).exists())  # covered by the monthly zip
        self.assertTrue((self.root / daily(day="2026-10-15")).exists())


if __name__ == "__main__":
    unittest.main()
