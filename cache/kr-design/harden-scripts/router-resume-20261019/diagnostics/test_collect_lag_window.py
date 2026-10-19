"""Pure controls only: never connect to the router or import production."""
import ast
import importlib.util
import io
import json
from pathlib import Path
import unittest

PATH = Path(__file__).with_name('collect_lag_window.py')
spec = importlib.util.spec_from_file_location('collector', PATH)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)
namespace = {}
exec(compile(collector.SCAN, '<scan>', 'exec'), namespace)
scan = namespace['scan']


def line(**row):
    return json.dumps(row, separators=(',', ':')).encode() + b'\n'


class CollectorTests(unittest.TestCase):
    def run_scan(self, data, **kwargs):
        args = dict(start=0, end=len(data), since=100, required={'BTCUSDT'},
                    index_required=False, anchor_start=0, anchor_end=len(data), owner='binance')
        args.update(kwargs)
        return scan(io.BytesIO(data), **args)

    def test_every_new_pid_lag_and_historical_anchor_retained(self):
        data = b''.join(line(rt_ns=t, lag='binance', loop_p99_ms=p) for t, p in ((90, 99), (100, 26.707), (110, 4), (120, 5)))
        result = self.run_scan(data)
        self.assertTrue(result['read_complete'])
        self.assertEqual([r['row']['rt_ns'] for r in result['lag_rows']], [100, 110, 120])
        self.assertEqual(len(result['anchored_lag_rows']), 4)
        self.assertEqual(result['lag_rows'][0]['row']['loop_p99_ms'], 26.707)

    def test_exact_saved_end_ignores_appends_and_partial_first_line(self):
        first = line(rt_ns=90, lag='binance')
        second = line(rt_ns=110, lag='binance')
        original = first + second
        result = self.run_scan(original + line(rt_ns=120, lag='binance'), start=7, end=len(original), anchor_start=7, anchor_end=len(original))
        self.assertTrue(result['read_complete'])
        self.assertEqual([r['row']['rt_ns'] for r in result['lag_rows']], [110])
        self.assertEqual(result['lag_rows'][0]['byte_start'], len(first))

    def test_truncate_partial_and_invalid_json_are_incomplete(self):
        data = line(rt_ns=110, lag='binance')
        for kwargs in ({'end':len(data)+1}, {'end':len(data)-1}):
            self.assertFalse(self.run_scan(data, **kwargs)['read_complete'])
        result = self.run_scan(b'{"rt_ns":110,"lag":"binance",broken}\n')
        self.assertFalse(result['read_complete'])
        self.assertEqual(len(result['parse_errors']), 1)
        self.assertFalse(self.run_scan(b'{"lag":"binance"}\n')['read_complete'])

    def test_book_json_stops_after_literal_coverage(self):
        data = line(rt_ns=110, symbol='BTCUSDT', bid='1', ask='2')
        data += b'{"rt_ns":120,"symbol":"BTCUSDT","bid":broken}\n'
        result = self.run_scan(data)
        self.assertTrue(result['read_complete'])
        self.assertEqual(set(result['symbols']), {'BTCUSDT'})
        self.assertIn('current-PID book rows only until coverage', result['json_validation_scope'])

    def test_index_has_one_owner_and_preserves_scope(self):
        data = line(rt_ns=110, symbol='PF_USDTUSD', index='1', worker='kraken-btc-eth')
        good = self.run_scan(data, required=set(), index_required=True, owner='kraken-btc-eth')
        self.assertEqual(good['index']['worker'], 'kraken-btc-eth')
        self.assertEqual(good['unexpected_index_rows'], [])
        wrong = self.run_scan(data, required=set(), owner='kraken-other')
        self.assertEqual(len(wrong['unexpected_index_rows']), 1)
        self.assertEqual(len(wrong['wrong_worker_rows']), 1)

    def test_worker_and_malformed_selected_object_controls(self):
        result = self.run_scan(line(rt_ns=110, lag='kraken', worker='kraken-other'), owner='kraken-btc-eth')
        self.assertEqual(len(result['wrong_worker_rows']), 1)
        bad = b'[{"rt_ns":110,"lag":"binance"}]\n'
        self.assertFalse(self.run_scan(bad)['read_complete'])

    def test_remote_is_syntax_valid_read_only_and_has_fixed_paths(self):
        tree = ast.parse(collector.REMOTE)
        forbidden = {'write', 'write_text', 'write_bytes', 'unlink', 'rename', 'replace', 'mkdir',
                     'rmdir', 'remove', 'kill', 'system', 'Popen', 'run', 'call', 'chmod', 'chown'}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
                self.assertNotIn(name, forbidden)
                if name == 'open':
                    for value in node.args:
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            self.assertNotRegex(value.value, r'^[wax]')
        self.assertIn("OWNERS=('binance','bybit','okx','kraken-btc-eth','kraken-other')", collector.REMOTE)
        self.assertIn("P('/data/tape/xv')/owner/(day+'.jsonl')", collector.REMOTE)


if __name__ == '__main__':
    unittest.main()
