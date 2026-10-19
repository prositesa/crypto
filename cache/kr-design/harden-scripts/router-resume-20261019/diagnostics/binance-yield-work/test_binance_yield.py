"""Deterministic 16/64 ready-queue progress, exact counts, semantic no-loss controls."""
import asyncio
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yield_controls import BASE, control, load


class BinanceYieldTests(unittest.TestCase):
    def test_binance16_all_continue_paths_and_negative_controls(self):
        fixture = json.loads((BASE / 'split-work/test-inputs/ready-burst-frames.json').read_bytes())
        books = [row['raw'] for row in fixture['books']]
        modes = [('book', books, False), ('control', [fixture['control']['raw']], False),
                 ('malformed', ['not JSON', 'pong'], False), ('handler-error', books, True)]
        baseline, candidate = load(False), load(True)
        for name, frames, handler_error in modes:
            with self.subTest(mode=name):
                old = asyncio.run(control(baseline, 'binance', frames, handler_error=handler_error))
                new = asyncio.run(control(candidate, 'binance', frames, handler_error=handler_error))
                disabled = asyncio.run(control(candidate, 'binance', frames, handler_error=handler_error, disabled=True))
                for result in (old, new, disabled):
                    self.assertEqual((result['received'], result['processed']), (1024, 1024))
                    self.assertEqual(result['errors'], [])
                self.assertTrue(new['progress'])
                self.assertLessEqual(new['max_frame_gap'], 16)
                self.assertGreater(old['max_frame_gap'], 16)  # old64 fails the proposed bound
                self.assertFalse(disabled['progress'])       # bypass production yield is detected
                self.assertEqual(new['top_calls'], old['top_calls'])
                self.assertEqual(new['top_semantic_sha256'], old['top_semantic_sha256'])
                if name == 'book':
                    self.assertEqual(new['top_calls'], 1024)
                    self.assertGreater(new['top_rows'], 0)

    def test_other_venues_keep_exact64_progress_bound(self):
        for venue in ('bybit', 'okx', 'kraken'):
            with self.subTest(venue=venue):
                old = asyncio.run(control(load(False), venue, ['not JSON', 'pong']))
                new = asyncio.run(control(load(True), venue, ['not JSON', 'pong']))
                self.assertEqual((new['received'], new['processed']), (1024, 1024))
                self.assertEqual(new['max_frame_gap'], 64)
                self.assertEqual(new, old)


if __name__ == '__main__': unittest.main()
