"""Create the self-contained affected test module; no canonical tree edits."""
import ast
from pathlib import Path

HERE = Path(__file__).resolve().parent
support = (HERE / 'yield_controls.py').read_text()
nodes = {node.name: node for node in ast.parse(support).body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
header = '''"""Binance16 and other64 ready-receive fairness, no-loss and real due-timer controls.

No wall-time assertion: a virtual clock advances100us per received frame for the due-timer
control. Network and live locks are never opened. All genuine fixture bytes stay unchanged.
"""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'stub'))
sys.path.insert(0, str(HERE.parent))
import xv_tops as xv
'''
helpers = '\n\n'.join(ast.get_source_segment(support, nodes[name]) for name in ('Files', 'ReadyWire', 'names', 'control'))
tests = '''

class ReadyQueueTests(unittest.TestCase):
    def modes(self):
        fixture = json.loads((HERE.parent / 'test-inputs/ready-burst-frames.json').read_bytes())
        books = [row['raw'] for row in fixture['books']]
        return [('book', books, False), ('control', [fixture['control']['raw']], False),
                ('malformed', ['not JSON', 'pong'], False), ('handler-error', books, True)]

    def test_every_receive_path_yields_and_bypass_is_detected_without_loss(self):
        for name, frames, handler_error in self.modes():
            with self.subTest(mode=name):
                new = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error))
                disabled = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error, disabled=True))
                for result in (new, disabled):
                    self.assertEqual((result['received'], result['processed']), (1024, 1024))
                    self.assertEqual(result['errors'], [])
                self.assertTrue(new['progress'])
                self.assertLessEqual(new['max_frame_gap'], 16)
                self.assertFalse(disabled['progress'])
                self.assertEqual(new['top_calls'], disabled['top_calls'])
                self.assertEqual(new['top_semantic_sha256'], disabled['top_semantic_sha256'])
                if name == 'book':
                    self.assertEqual(new['top_calls'], 1024)
                    self.assertGreater(new['top_rows'], 0)

    def test_other_venues_keep_exact64_progress_bound(self):
        for venue in ('bybit', 'okx', 'kraken'):
            with self.subTest(venue=venue):
                result = asyncio.run(control(xv, venue, ['not JSON', 'pong']))
                self.assertEqual((result['received'], result['processed']), (1024, 1024))
                self.assertEqual(result['max_frame_gap'], 64)
                self.assertEqual(result['errors'], [])

    def test_newly_due_real_sleep_timer_has_bounded_frame_delay(self):
        for name, frames, handler_error in self.modes():
            with self.subTest(mode=name):
                new = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error, virtual_timer=True))
                disabled = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error, virtual_timer=True, disabled=True))
                self.assertLessEqual(new['due_timer_received_count'], 148)
                self.assertEqual(disabled['due_timer_received_count'], 1024)
                self.assertEqual((new['received'], new['processed']), (1024, 1024))
                self.assertEqual(new['errors'], [])
                self.assertEqual(new['top_semantic_sha256'], disabled['top_semantic_sha256'])


if __name__ == '__main__': unittest.main()
'''
(HERE / 'test_ready_queue.py').write_text(header + '\n\n' + helpers + tests, encoding='utf-8', newline='')
