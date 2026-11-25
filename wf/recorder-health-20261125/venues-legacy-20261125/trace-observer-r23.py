"""Bounded readonly exact-path venues observation; no provider calls or effects."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

BINDINGS = {'known_workers': [{'name': 'tape', 'lock_path': '/data/tape/.lock', 'before': {'pid': 14050, 'uid': 1000, 'ppid': 1, 'pgrp': 14050, 'sid': 14050, 'birth_ticks': 33163344, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/tape_recorder.py'], 'locks': [{'path': '/data/tape/.lock', 'fd': '7', 'dev': 66304, 'ino': 46401242, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:live', 'lock_path': '/data/tape/public-market/.live.lock', 'before': {'pid': 4774, 'uid': 1000, 'ppid': 4710, 'pgrp': 4710, 'sid': 4710, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_recorder.py', 'live', '--root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/.live.lock', 'fd': '3', 'dev': 66304, 'ino': 46401811, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:ratios', 'lock_path': '/data/tape/public-market/.ratios.lock', 'before': {'pid': 4775, 'uid': 1000, 'ppid': 4711, 'pgrp': 4711, 'sid': 4711, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_recorder.py', 'ratios', '--root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/.ratios.lock', 'fd': '3', 'dev': 66304, 'ino': 46401809, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:history', 'lock_path': '/data/tape/public-market/.history.lock', 'before': {'pid': 4771, 'uid': 1000, 'ppid': 4712, 'pgrp': 4712, 'sid': 4712, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_recorder.py', 'history', '--root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/.history.lock', 'fd': '3', 'dev': 66304, 'ino': 46401810, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:archive', 'lock_path': '/data/archive/manifests/public-history/history.lock', 'before': {'pid': 10789, 'uid': 1000, 'ppid': 4713, 'pgrp': 4713, 'sid': 4713, 'birth_ticks': 30596899, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_history.py', 'loop', '--root', '/data/archive', '--inventory', '/data/recorder/market-symbols.json', '--initial-plan', '/data/recorder/aggTrades-seed-plan.json'], 'locks': [{'path': '/data/archive/manifests/public-history/history.lock', 'fd': '3', 'dev': 66304, 'ino': 58339683, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:reconcile', 'lock_path': '/data/tape/public-market/reconciliation/scheduler.lock', 'before': {'pid': 4772, 'uid': 1000, 'ppid': 4714, 'pgrp': 4714, 'sid': 4714, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_reconcile.py', 'loop', '--live-root', '/data/tape/public-market', '--archive-root', '/data/archive', '--output-root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/reconciliation/scheduler.lock', 'fd': '3', 'dev': 66304, 'ino': 46401804, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:deribit', 'lock_path': '/data/tape/public-market/.deribit-options.lock', 'before': {'pid': 4766, 'uid': 1000, 'ppid': 4715, 'pgrp': 4715, 'sid': 4715, 'birth_ticks': 26154023, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_deribit_recorder.py', '--root', '/data/tape/public-market'], 'locks': [{'path': '/data/tape/public-market/.deribit-options.lock', 'fd': '3', 'dev': 66304, 'ino': 46401808, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:liquidations', 'lock_path': '/data/tape/public-market/.liquidations.lock', 'before': {'pid': 11505, 'uid': 1000, 'ppid': 10697, 'pgrp': 10697, 'sid': 10697, 'birth_ticks': 31059432, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_liquidation_recorder.py', '--root', '/data/tape/public-market'], 'locks': [{'path': '/data/tape/public-market/.liquidations.lock', 'fd': '3', 'dev': 66304, 'ino': 46402037, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:binance', 'lock_path': '/data/tape/.xv-binance.lock', 'before': {'pid': 103, 'uid': 1000, 'ppid': 1, 'pgrp': 103, 'sid': 103, 'birth_ticks': 22064877, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--venue', 'binance'], 'locks': [{'path': '/data/tape/.xv-binance.lock', 'fd': '7', 'dev': 66304, 'ino': 46401532, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:bybit', 'lock_path': '/data/tape/.xv-bybit.lock', 'before': {'pid': 120, 'uid': 1000, 'ppid': 1, 'pgrp': 120, 'sid': 120, 'birth_ticks': 22065086, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--venue', 'bybit'], 'locks': [{'path': '/data/tape/.xv-bybit.lock', 'fd': '7', 'dev': 66304, 'ino': 46401536, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:okx', 'lock_path': '/data/tape/.xv-okx.lock', 'before': {'pid': 127, 'uid': 1000, 'ppid': 1, 'pgrp': 127, 'sid': 127, 'birth_ticks': 22065296, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--venue', 'okx'], 'locks': [{'path': '/data/tape/.xv-okx.lock', 'fd': '7', 'dev': 66304, 'ino': 46401539, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:kraken-btc-eth', 'lock_path': '/data/tape/.xv-kraken-btc-eth.lock', 'before': {'pid': 134, 'uid': 1000, 'ppid': 1, 'pgrp': 134, 'sid': 134, 'birth_ticks': 22065506, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--worker', 'kraken-btc-eth'], 'locks': [{'path': '/data/tape/.xv-kraken-btc-eth.lock', 'fd': '6', 'dev': 66304, 'ino': 46401498, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:kraken-other', 'lock_path': '/data/tape/.xv-kraken-other.lock', 'before': {'pid': 142, 'uid': 1000, 'ppid': 1, 'pgrp': 142, 'sid': 142, 'birth_ticks': 22065716, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--worker', 'kraken-other'], 'locks': [{'path': '/data/tape/.xv-kraken-other.lock', 'fd': '6', 'dev': 66304, 'ino': 46401560, 'flock_write': True}], 'same_birth_at_recheck': True}}], 'evidence': {'oi_postpacket': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\oi-recovery-20261125\\official-deploy-r8-post1.json', 'sha256': 'fbe445a7d4d5b2a72e02ed4d66f3653ae084aea232e4ae54081918d5727b77e2'}, 'oi_ssh_status': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\oi-recovery-20261125\\official-deploy-r8-post1-ssh-status.json', 'sha256': '24751cbbd596b130aacc7c2b2d89a918ab03059f9a23392d3cbeee51ccf7382b'}, 'oi_verification': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\oi-recovery-20261125\\official-deploy-r8-verification-interval2.json', 'sha256': '76a965e6285de0692c268b3caa721dc494df55abf5f090b60f74152ec0441008', 'actual_status': 'VERIFIED_STORED_OI_RECOVERY_USING_DOCUMENTED_INTERVAL_ENDS'}, 'venues_before': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\okx-funding-batch-20261125\\runtime-observations\\official-deploy-r16.json', 'sha256': '514ec8a50024caa8e18da64824e6d9ea4222e0997f34ad4c88da85e63f6e76a6'}, 'venues_before_ssh_status': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\okx-funding-batch-20261125\\runtime-observations\\official-deploy-r16-ssh-status.json', 'sha256': '289968dc1f6c340555270d9655ad750855e46dacb02d64fdbf08afb069626649'}}, 'venues_before': {'funding': {'checkpoint': {'path': '/data/archive/manifests/okx-funding-patch.json', 'missing_at_read': True}, 'summary': {'path': '/data/archive/manifests/okx-funding.summary.json', 'bytes': 2169, 'sha256': 'ac83a1b54ca2db84088f1d10d081a6d1a30d74cb3bbb7638c8c9077377ec1cbd', 'dev': 66304, 'ino': 46662473, 'mtime_ns': 1795536006163601976, 'stable_at_read': True, 'value': {'built_at': '2026-11-24T16:00:06Z', 'dataset': 'funding', 'days_without_file': ['2021-10-01', '2021-10-02', '2021-10-03', '2021-10-04', '2021-10-05', '2021-10-06', '2021-10-07', '2021-10-08', '2021-10-09', '2021-10-10', '2021-10-11', '2021-10-12', '2021-10-13', '2021-10-14', '2021-10-15', '2021-10-16', '2021-10-17', '2021-10-18', '2021-10-19', '2021-10-20', '2021-10-21', '2021-10-22', '2021-10-23', '2021-10-24', '2021-10-25', '2021-10-26', '2021-10-27', '2021-10-28', '2021-10-29', '2021-10-30', '2021-10-31', '2021-11-01', '2021-11-02', '2021-11-03', '2021-11-04', '2021-11-05', '2021-11-06', '2021-11-07', '2021-11-08', '2021-11-09', '2021-11-10', '2021-11-11', '2021-11-12', '2021-11-13', '2021-11-14', '2021-11-15', '2021-11-16', '2021-11-17', '2021-11-18', '2021-11-19', '2021-11-20', '2021-11-21', '2021-11-22', '2021-11-23', '2021-11-24', '2021-11-25', '2021-11-26', '2021-11-27', '2021-11-28', '2021-11-29', '2021-11-30', '2021-12-01', '2021-12-02', '2021-12-03', '2021-12-04', '2021-12-05', '2021-12-06', '2021-12-07', '2021-12-08', '2021-12-09', '2021-12-10', '2021-12-11', '2021-12-12', '2021-12-13', '2021-12-14', '2021-12-15', '2021-12-16', '2021-12-17', '2021-12-18', '2021-12-19', '2021-12-20', '2021-12-21', '2021-12-22', '2021-12-23', '2021-12-24', '2021-12-25', '2021-12-26', '2021-12-27', '2021-12-28', '2021-12-29', '2021-12-30', '2021-12-31', '2022-01-01', '2022-01-02', '2022-01-03', '2022-01-04', '2022-01-05', '2022-01-06', '2022-01-07', '2022-01-08', '2022-01-09', '2022-01-10', '2022-01-11', '2022-01-12', '2022-01-13', '2022-01-14', '2022-01-15', '2022-01-16', '2026-10-22', '2026-10-23', '2026-10-24', '2026-10-25', '2026-10-26', '2026-10-27', '2026-10-28', '2026-10-29', '2026-10-30', '2026-10-31', '2026-11-01', '2026-11-02', '2026-11-03', '2026-11-04'], 'est_gb': 0.02, 'rows': 1788, 'sha256': '7de29dda8191eb57648ad801c4925df68ce7c008244a7c12513e74aa3fce7efe', 'venue': 'okx'}}, 'candle_manifest': {'path': '/data/archive/manifests/okx-candles_1m.jsonl', 'bytes': 437831, 'sha256': 'd099ee2dad26d2b114aa5c50bc7b56c85690821a5e4626bbf87ed8ef960a0e29', 'dev': 66304, 'ino': 46662491, 'mtime_ns': 1795536002843628541, 'stable_at_read': True, 'rows': 1896, 'malformed_rows': 0}, 'funding_manifest': {'path': '/data/archive/manifests/okx-funding.jsonl', 'bytes': 402224, 'sha256': '7de29dda8191eb57648ad801c4925df68ce7c008244a7c12513e74aa3fce7efe', 'dev': 66304, 'ino': 46662523, 'mtime_ns': 1795536006063602776, 'stable_at_read': True, 'rows': 1788, 'malformed_rows': 0}, 'funding_ledger': {'path': '/data/archive/manifests/okx-funding.done.jsonl', 'bytes': 687120, 'sha256': '77e48af194ff548b43c8caa1fd4793d94ca2404dc994e914743b04e6566e65ed', 'dev': 66304, 'ino': 46662509, 'mtime_ns': 1795536065523127007, 'stable_at_read': True, 'rows': 1788, 'malformed_rows': 0}, 'manifest_summary_hash_matches': True, 'affected_months_from_published_plan': ['2021-10', '2021-11', '2021-12', '2022-01'], 'affected_months_truncated': False, 'monthly_manifest_keys': [], 'monthly_keys_truncated': False, 'month_coverage': {'2021-10': {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0, 'missing_or_unverified_observed': 0, 'listing_checkpoint': None}, '2021-11': {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0, 'missing_or_unverified_observed': 0, 'listing_checkpoint': None}, '2021-12': {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0, 'missing_or_unverified_observed': 0, 'listing_checkpoint': None}, '2022-01': {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0, 'missing_or_unverified_observed': 0, 'listing_checkpoint': None}}, 'monthly_presence_checked': 0, 'monthly_presence_scan_truncated': False, 'new_monthly_manifest_keys': [], 'new_key_comparison_complete': False, 'prior_sample_slots': 0, 'prior_sample_slots_observed': 0, 'prior_samples_truncated': False, 'samples': [{'key': 'okx/funding/ALLSWAP/allswap-fundingrates-2021-09-01.zip', 'bytes': 4419, 'mtime_ns': 1792106332897484917, 'dev': 66304, 'ino': 52179373, 'stable_at_read': True, 'prefix_bytes': 4096, 'prefix_sha256': 'a28f991f5b01af1a05c9d9805c9fb7c3d596d5df6eba49fd15378d5c70580b2d', 'full_bytes_hashed': True, 'full_sha256': 'd73e0c377e9e54d5a37983ee6e9e850c7dfb03bffe1244484ff921e82dd8692e', 'full_md5': 'bd05f53c9dd8b29ebd2919a37f6a1fa0', 'ledger': {'bytes': 4419, 'md5': 'bd05f53c9dd8b29ebd2919a37f6a1fa0', 'checksum': 'content-md5', 'at': '2026-10-15T23:18:52Z', 'url': 'https://static.okx.com/cdn/okex/traderecords/swaprates/daily/20210901/allswap-fundingrates-2021-09-01.zip?v=1001'}, 'ledger_bytes_match': True, 'full_md5_matches_ledger': True, 'matches_recorded_external_checksum_policy': True}, {'key': 'okx/funding/ALLSWAP/allswap-fundingrates-2026-11-23.zip', 'bytes': 17115, 'mtime_ns': 1795536065313128688, 'dev': 66304, 'ino': 52181566, 'stable_at_read': True, 'prefix_bytes': 4096, 'prefix_sha256': 'f61fc740b48f957beeeb48a51a2b4189db4dfb2d32c80503dbd3e98203d07a73', 'full_bytes_hashed': True, 'full_sha256': '2e51c72b1a14241bdbcf39d4bf858e6fa3e605fa641d19a2295b1a00c1ca9c80', 'full_md5': 'aaf6eae7569b2de53e8b2c8eb89b2b17', 'ledger': {'bytes': 17115, 'md5': 'aaf6eae7569b2de53e8b2c8eb89b2b17', 'checksum': 'content-md5', 'at': '2026-11-24T16:01:05Z', 'url': 'https://static.okx.com/cdn/okex/traderecords/swaprates/daily/20261123/allswap-fundingrates-2026-11-23.zip?v=1001'}, 'ledger_bytes_match': True, 'full_md5_matches_ledger': True, 'matches_recorded_external_checksum_policy': True}], 'limits': 'Checkpoint means listing committed after manifest, not download completion. Ledger counts plus sizes are metadata only; full small-file MD5 samples are stated separately. Up to12prior samples/24total samples/1024known monthly file stats/2048monthly keys. No archive-wide checksum/census or all-history claim.'}, 'venues_log': {'path': '/data/archive/venues.log', 'bytes': 2346111, 'dev': 66304, 'ino': 46662465, 'sample_start_offset': 2280575, 'sample_bytes': 65536, 'baseline_append_fully_observed': False, 'tail_lines': ['2026-11-24 20:48:53,144 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_COWUSD/PF_COWUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,153 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_CYBERUSD/PF_CYBERUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,162 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_DEEPUSD/PF_DEEPUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,174 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_DEGENUSD/PF_DEGENUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,189 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_DOGSUSD/PF_DOGSUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,209 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_DYMUSD/PF_DYMUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,223 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ENJUSD/PF_ENJUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,260 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_FLUXUSD/PF_FLUXUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,297 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_GMTUSD/PF_GMTUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,306 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_GMXUSD/PF_GMXUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,313 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_GRIFFAINUSD/PF_GRIFFAINUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,330 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_HFTUSD/PF_HFTUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,344 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_HMSTRUSD/PF_HMSTRUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,364 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_INITUSD/PF_INITUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,374 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_IOTAUSD/PF_IOTAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:48:53,380 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_IOUSD/PF_IOUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:03,030 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_KAVAUSD/PF_KAVAUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', "2026-11-24 20:49:15,030 INFO venue-kraken kraken liqvol_1h: 2759/5694 files {'skip': 2634, 'sealed': 44, 'ok': 81}, 17295 requests, 120 s", '2026-11-24 20:49:21,042 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_KSMUSD/PF_KSMUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:21,050 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_LAYERUSD/PF_LAYERUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:31,027 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_LQTYUSD/PF_LQTYUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:49:54,032 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_LSKUSD/PF_LSKUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:54,063 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_METISUSD/PF_METISUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:54,075 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_MINAUSD/PF_MINAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:54,081 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_MIRAUSD/PF_MIRAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:54,113 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_NEOUSD/PF_NEOUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:54,121 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_NMRUSD/PF_NMRUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:49:54,138 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_OGNUSD/PF_OGNUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:50:04,025 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ONTUSD/PF_ONTUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:50:27,025 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ORCAUSD/PF_ORCAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:50:37,019 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_PEOPLEUSD/PF_PEOPLEUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:51:10,020 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_PIXELUSD/PF_PIXELUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', "2026-11-24 20:51:16,024 INFO venue-kraken kraken liqvol_1h: 3953/5694 files {'skip': 3733, 'sealed': 58, 'ok': 162}, 17416 requests, 241 s", '2026-11-24 20:51:43,036 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_PNUTUSD/PF_PNUTUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:52:06,029 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_POWRUSD/PF_POWRUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:06,038 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_PROMPTUSD/PF_PROMPTUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:06,053 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_RAREUSD/PF_RAREUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:06,073 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_REZUSD/PF_REZUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:06,084 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_RLCUSD/PF_RLCUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:06,111 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_SKLUSD/PF_SKLUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:06,130 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_SPELLUSD/PF_SPELLUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:16,031 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_SSVUSD/PF_SSVUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:52:39,045 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_STEEMUSD/PF_STEEMUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:39,055 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_STGUSD/PF_STGUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:39,076 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_SUSD/PF_SUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:39,083 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_SWARMSUSD/PF_SWARMSUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:39,110 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_THETAUSD/PF_THETAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:39,120 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_TNSRUSD/PF_TNSRUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:52:49,020 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_TREADUSD/PF_TREADUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:53:12,044 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_TUSD/PF_TUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:53:12,054 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_UMAUSD/PF_UMAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:53:22,022 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_USUALUSD/PF_USUALUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', "2026-11-24 20:53:22,022 INFO venue-kraken kraken liqvol_1h: 5218/5694 files {'skip': 4893, 'sealed': 77, 'ok': 248}, 17542 requests, 367 s", '2026-11-24 20:53:45,031 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_VELOUSD/PF_VELOUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:53:45,061 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_XCNUSD/PF_XCNUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:53:45,076 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_YGGUSD/PF_YGGUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:53:55,023 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ZBTUSD/PF_ZBTUSD-liqvol-1h-2026-10.csv.gz: sealed from 21 daily files (21 deleted)', '2026-11-24 20:54:18,039 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ZEREBROUSD/PF_ZEREBROUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:54:18,047 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ZETAUSD/PF_ZETAUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:54:18,058 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ZILUSD/PF_ZILUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', '2026-11-24 20:54:18,068 INFO ThreadPoolExecutor-16_0 kraken/liqvol_1h/PF_ZRXUSD/PF_ZRXUSD-liqvol-1h-2026-10.csv.gz: sealed from 1 daily files (1 deleted)', "2026-11-24 20:54:18,068 INFO venue-kraken kraken liqvol_1h: 5694/5694 files {'skip': 5315, 'sealed': 85, 'ok': 294}, 17598 requests, 423 s", '2026-11-24 20:54:28,782 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_1INCHUSD/PF_1INCHUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:55:01,788 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_AGLDUSD/PF_AGLDUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:55:34,783 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_BBUSD/PF_BBUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:56:07,777 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_KAVAUSD/PF_KAVAUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', "2026-11-24 20:56:19,726 INFO venue-kraken kraken liqvol_1m: 85/307 files {'sealed': 4, 'ok': 81}, 17719 requests, 120 s", '2026-11-24 20:56:35,797 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_LQTYUSD/PF_LQTYUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:57:08,784 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_ONTUSD/PF_ONTUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:57:41,788 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_PEOPLEUSD/PF_PEOPLEUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:58:14,791 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_PIXELUSD/PF_PIXELUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', "2026-11-24 20:58:20,734 INFO venue-kraken kraken liqvol_1m: 170/307 files {'sealed': 8, 'ok': 162}, 17840 requests, 241 s", '2026-11-24 20:58:47,779 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_PNUTUSD/PF_PNUTUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:59:20,783 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_SSVUSD/PF_SSVUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 20:59:53,780 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_TREADUSD/PF_TREADUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', '2026-11-24 21:00:26,784 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_USUALUSD/PF_USUALUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', "2026-11-24 21:00:26,786 INFO venue-kraken kraken liqvol_1m: 260/307 files {'sealed': 12, 'ok': 248}, 17966 requests, 367 s", '2026-11-24 21:00:59,776 INFO ThreadPoolExecutor-17_0 kraken/liqvol_1m/PF_ZBTUSD/PF_ZBTUSD-liqvol-1m-2026-10.csv.gz: sealed from 4 daily files (4 deleted)', "2026-11-24 21:01:22,717 INFO venue-kraken kraken liqvol_1m: 307/307 files {'sealed': 13, 'ok': 294}, 18022 requests, 423 s", "2026-11-24 21:01:24,356 INFO venue-kraken kraken sync finished in 18084 s: {'funding_1h': {'skip': 8259, 'ok': 503, 'sealed': 90}, 'klines_1m': {'skip': 13983, 'ok': 444, 'sealed': 85}, 'oi_5m': {'skip': 13321, 'ok': 444, 'sealed': 85}, 'liqvol_1h': {'skip': 10677, 'ok': 392, 'sealed': 85}, 'liqvol_1m': {'skip': 3815, 'ok': 2118, 'sealed': 84}, 'mark_1m': {'skip': 1938, 'sealed': 46, 'ok': 1374}, 'index_1m': {'skip': 2024, 'sealed': 48, 'ok': 1420}}; 18022 requests, 0.42 GB"]}}}  # replaced only with host-derived actual successful OI post-read inputs
APP = '/data/archive/venues.py'
PY = '/data/recorder/venv/bin/python'
ROOT = Path('/data/archive')
STATE = ROOT / 'manifests'
VENUES = ('bybit', 'okx', 'kraken')
FUNDING_KEY = re.compile(r'okx/funding/(?:ALLSWAP/allswap-fundingrates-\d{4}-\d{2}-\d{2}|[A-Z0-9]{1,30}-USDT-SWAP/[A-Z0-9]{1,30}-USDT-SWAP-fundingrates-\d{4}-\d{2})\.zip\Z')
MONTH = re.compile(r'\d{4}-(?:0[1-9]|1[0-2])\Z')
READ_BUDGET = 8 * 1024 * 1024


def process(pid, lock_path=None):
    folder = Path("/proc") / str(pid)
    try:
        before = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
        argv = (folder / "cmdline").read_bytes().rstrip(b"\0").decode().split("\0")
        result = {"pid": pid, "uid": folder.stat().st_uid, "ppid": int(before[1]),
                  "pgrp": int(before[2]), "sid": int(before[3]),
                  "birth_ticks": int(before[19]), "argv": argv, "locks": []}
        if lock_path is not None:
            resource = lock_path.stat()
            descriptors = list((folder / "fd").iterdir())
            if len(descriptors) > 128:
                raise OSError("readonly descriptor bound exceeded")
            for descriptor in descriptors:
                try:
                    state = descriptor.stat()
                except FileNotFoundError:
                    continue
                if (state.st_dev, state.st_ino) == (resource.st_dev, resource.st_ino):
                    info = (folder / "fdinfo" / descriptor.name).read_text()
                    held = bool(re.search(r"^lock:\s+\d+: FLOCK\s+ADVISORY\s+WRITE\s+" + str(pid) + r"\s", info, re.M))
                    result["locks"].append({"path": str(lock_path), "fd": descriptor.name,
                                            "dev": state.st_dev, "ino": state.st_ino,
                                            "flock_write": held})
        after = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
        result["same_birth_at_recheck"] = before[19] == after[19]
        return result
    except (OSError, ValueError, IndexError, UnicodeError) as exc:
        return {"pid": pid, "error": type(exc).__name__, "detail": str(exc)[:160]}


def error(exc):
    return {'error': type(exc).__name__, 'detail': str(exc)[:200]}


def snapshot(path, limit):
    global READ_BUDGET
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > min(limit, READ_BUDGET):
            raise ValueError('regular-file bounded read unavailable; size=' + str(before.st_size))
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    READ_BUDGET -= len(raw)
    if len(raw) > limit:
        raise ValueError('file grew beyond read limit')
    current = path.stat()
    keys = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
    return raw, {'path': str(path), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                 'dev': before.st_dev, 'ino': before.st_ino, 'mtime_ns': before.st_mtime_ns,
                 'stable_at_read': keys(before) == keys(after) == keys(current)}


def small(path, limit=65536):
    try:
        raw, meta = snapshot(path, limit)
        return {**meta, 'value': json.loads(raw)}
    except FileNotFoundError:
        return {'path': str(path), 'missing_at_read': True}
    except (OSError, ValueError, UnicodeError) as exc:
        return {'path': str(path), **error(exc)}


def jsonlines(path):
    try:
        raw, meta = snapshot(path, 2 * 1024 * 1024)
        rows = []
        malformed = 0
        for line in raw.splitlines():
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('row is not an object')
                rows.append(row)
            except (ValueError, UnicodeError):
                malformed += 1
        return rows, {**meta, 'rows': len(rows), 'malformed_rows': malformed}
    except (OSError, ValueError, UnicodeError) as exc:
        return [], {'path': str(path), **error(exc)}


def positive(worker):
    return (not worker.get('error') and worker.get('uid') == 1000
            and worker.get('same_birth_at_recheck') is True
            and any(row.get('flock_write') is True for row in worker.get('locks', [])))


def actual_locks(worker):
    return sorted((row['path'], row['dev'], row['ino']) for row in worker.get('locks', [])
                  if row.get('flock_write') is True)


def venues_owner(name):
    path = ROOT / name
    try:
        raw, meta = snapshot(path, 4096)
        text = raw.decode('ascii').strip()
        row = {**meta, 'lock_text': text, 'status': 'UNVERIFIED_NOT_ABSENCE'}
        if not text.isascii() or not text.isdecimal() or not 1 < int(text) < 2**31:
            return {**row, 'reason': 'empty/non-PID lock text does not establish free ownership'}
        worker = process(int(text), path)
        argv = worker.get('argv', [])
        command = argv[3:] if argv[:3] == [PY, '-I', APP] else []
        accepted = command == ['loop'] if name == '.venues-loop.lock' else (
            command in (['loop'], ['sync'])
            or (len(command) >= 2 and command[0] == 'fetch'
                and all(value in VENUES for value in command[1:]) and len(command[1:]) <= 3)
            or (len(command) == 2 and command[0] == 'list' and command[1] in VENUES))
        ready = positive(worker) and accepted
        return {**row, 'process': worker, 'known_full_argv': accepted,
                'standalone_session': worker.get('sid') == worker.get('pgrp') == int(text),
                'status': 'POSITIVE_CURRENT_OWNER' if ready else 'UNVERIFIED_STALE_OR_IDLE_NO_FREE_CLAIM',
                'meaning': 'A work lock may retain an idle loop or departed old-writer PID; no global holder scan or lock acquisition was performed.'}
    except (OSError, ValueError, UnicodeError) as exc:
        return {'path': str(path), 'status': 'UNVERIFIED_NOT_ABSENCE', **error(exc)}


def funding_path(key):
    if not isinstance(key, str) or not FUNDING_KEY.fullmatch(key):
        raise ValueError('not a closed OKX funding archive key')
    path = ROOT / key
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('funding key would leave archive root or names a symlink')
    return path


def funding_sample(key, records, old=None):
    try:
        path = funding_path(key)
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError('not a regular funding file')
            prefix_n = old['prefix_bytes'] if old is not None else min(4096, before.st_size)
            if type(prefix_n) is not int or not 0 <= prefix_n <= 4096:
                raise ValueError('sample prefix bound differs')
            raw = stream.read(65536 if before.st_size <= 65536 else prefix_n)
            after = os.fstat(stream.fileno())
        current = path.stat()
        stable = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) == (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) == (
            current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
        prefix_sha = hashlib.sha256(raw[:prefix_n]).hexdigest()
        full = len(raw) == before.st_size
        md5 = hashlib.md5(raw, usedforsecurity=False).hexdigest() if full else None
        record = records.get(key, {})
        row = {'key': key, 'bytes': before.st_size, 'mtime_ns': before.st_mtime_ns,
               'dev': before.st_dev, 'ino': before.st_ino, 'stable_at_read': stable,
               'prefix_bytes': prefix_n, 'prefix_sha256': prefix_sha,
               'full_bytes_hashed': full, 'full_sha256': hashlib.sha256(raw).hexdigest() if full else None,
               'full_md5': md5, 'ledger': {field: record.get(field) for field in ('bytes', 'md5', 'checksum', 'at', 'url')},
               'ledger_bytes_match': record.get('bytes') == before.st_size,
               'full_md5_matches_ledger': stable and full and md5 == record.get('md5')}
        row['matches_recorded_external_checksum_policy'] = (
            row['full_md5_matches_ledger'] and row['ledger_bytes_match']
            and record.get('checksum') in ('content-md5', 'etag'))
        if old is not None:
            row['prior_prefix_preserved_and_nonshrink'] = (
                stable and before.st_size >= old['bytes'] and prefix_sha == old['prefix_sha256'])
        return row
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'key': key, **error(exc)}


def funding_data(prior):
    checkpoints = small(STATE / 'okx-funding-patch.json')
    summary = small(STATE / 'okx-funding.summary.json')
    candle_rows, candle_meta = jsonlines(STATE / 'okx-candles_1m.jsonl')
    rows, manifest_meta = jsonlines(STATE / 'okx-funding.jsonl')
    ledger_rows, ledger_meta = jsonlines(STATE / 'okx-funding.done.jsonl')
    records = {row['key']: row for row in ledger_rows if isinstance(row.get('key'), str)}
    settled = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=8, days=-3)).strftime('%Y-%m')
    funded = {row.get('period') for row in rows if '/ALLSWAP/' in str(row.get('key', ''))}
    affected = sorted({row['period'][:7] for row in candle_rows if isinstance(row.get('period'), str)
                       and MONTH.fullmatch(row['period'][:7]) and row['period'] not in funded
                       and row['period'][:7] < settled})
    monthly = {row['key']: row for row in rows if isinstance(row.get('key'), str)
               and '/ALLSWAP/' not in row['key'] and FUNDING_KEY.fullmatch(row['key'])}
    keys = sorted(monthly)
    prior_keys = set(prior.get('monthly_manifest_keys', []))
    new_keys = [key for key in keys if key not in prior_keys] if prior else []
    month_counts = {}
    checked_keys = keys[:1024]
    for key in checked_keys:
        month = monthly[key].get('period')
        if not isinstance(month, str) or not MONTH.fullmatch(month):
            continue
        count = month_counts.setdefault(month, {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0,
                                                 'missing_or_unverified_observed': 0})
        count['manifest_keys_observed'] += 1
        try:
            size = funding_path(key).stat().st_size
            matched = records.get(key, {}).get('bytes') == size
        except (OSError, ValueError):
            matched = False
        count['ledger_size_matches_observed' if matched else 'missing_or_unverified_observed'] += 1
    state = checkpoints.get('value', {})
    for month in sorted(set(affected) | set(month_counts))[:24]:
        row = month_counts.setdefault(month, {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0,
                                              'missing_or_unverified_observed': 0})
        row['listing_checkpoint'] = state.get(month) if isinstance(state, dict) else None
    old_samples = {row['key']: row for row in prior.get('samples', [])
                   if isinstance(row, dict) and 'prefix_sha256' in row and isinstance(row.get('key'), str)}
    selected = list(old_samples)[:12]
    for month in affected[:8]:
        candidates = [key for key in new_keys if monthly[key].get('period') == month]
        selected.extend(candidates[:2])
    selected.extend(keys[:2])
    daily_keys = [row['key'] for row in rows if isinstance(row.get('key'), str)
                  and '/ALLSWAP/' in row['key'] and FUNDING_KEY.fullmatch(row['key'])]
    if daily_keys:
        selected.extend((min(daily_keys), max(daily_keys)))
    selected = list(dict.fromkeys(selected))[:24]
    return {'checkpoint': checkpoints, 'summary': summary, 'candle_manifest': candle_meta,
            'funding_manifest': manifest_meta, 'funding_ledger': ledger_meta,
            'manifest_summary_hash_matches': summary.get('value', {}).get('sha256') == manifest_meta.get('sha256')
                if isinstance(summary.get('value'), dict) else False,
            'affected_months_from_published_plan': affected[:24], 'affected_months_truncated': len(affected) > 24,
            'monthly_manifest_keys': keys[:2048], 'monthly_keys_truncated': len(keys) > 2048,
            'month_coverage': month_counts, 'monthly_presence_checked': len(checked_keys),
            'monthly_presence_scan_truncated': len(keys) > 1024, 'new_monthly_manifest_keys': new_keys[:2048],
            'new_key_comparison_complete': bool(prior and not prior.get('monthly_keys_truncated')
                                                and prior.get('funding_manifest', {}).get('stable_at_read')
                                                and prior.get('funding_manifest', {}).get('malformed_rows') == 0
                                                and len(keys) <= 2048 and not manifest_meta.get('error')
                                                and manifest_meta.get('stable_at_read')
                                                and manifest_meta.get('malformed_rows') == 0),
            'prior_sample_slots': len(old_samples),
            'prior_sample_slots_observed': sum(key in old_samples for key in selected),
            'prior_samples_truncated': len(old_samples) > 12,
            'samples': [funding_sample(key, records, old_samples.get(key)) for key in selected],
            'limits': 'Checkpoint means listing committed after manifest, not download completion. Ledger counts plus sizes are metadata only; full small-file MD5 samples are stated separately. Up to12prior samples/24total samples/1024known monthly file stats/2048monthly keys. No archive-wide checksum/census or all-history claim.'}


def known_log(prior):
    path = ROOT / 'venues.log'
    try:
        with path.open('rb') as stream:
            state = os.fstat(stream.fileno())
            start = max(0, state.st_size - 65536)
            same_file = prior and (prior.get('dev'), prior.get('ino')) == (state.st_dev, state.st_ino)
            if same_file and 0 <= prior.get('bytes', -1) <= state.st_size:
                start = max(start, prior['bytes'])
            stream.seek(start)
            raw = stream.read(65536)
        return {'path': str(path), 'bytes': state.st_size, 'dev': state.st_dev, 'ino': state.st_ino,
                'sample_start_offset': start, 'sample_bytes': len(raw),
                'baseline_append_fully_observed': bool(same_file and start == prior.get('bytes')),
                'tail_lines': raw.decode('utf-8', 'replace').splitlines()[-80:]}
    except (OSError, ValueError) as exc:
        return {'path': str(path), **error(exc)}


_TRACE_COUNT = 0


def _trace_event(stage):
    global _TRACE_COUNT
    if _TRACE_COUNT < 48:
        print(json.dumps({'trace_stage': str(stage)[:120],
                          'utc': dt.datetime.now(dt.UTC).isoformat(),
                          'monotonic_ns': time.monotonic_ns()}), file=sys.stderr, flush=True)
    _TRACE_COUNT += 1


def _trace_venues_owner(name):
    _trace_event('VENUES_OWNER_BEGIN:' + name)
    value = venues_owner(name)
    _trace_event('VENUES_OWNER_END:' + name)
    return value


def _trace_known_log(prior):
    _trace_event('KNOWN_LOG_BEGIN')
    value = known_log(prior)
    _trace_event('KNOWN_LOG_END')
    return value


if not isinstance(BINDINGS, dict):
    raise RuntimeError('Host caller must bind actual successful OI post-read; template is prepare-only')
started = dt.datetime.now(dt.UTC).isoformat()
source_hashes = {}
for name, limit in (('venues.py', 262144), ('start-venues.sh', 65536), ('restart-venues.sh', 65536)):
    _trace_event('SOURCE_BEGIN:' + name)
    try:
        _, source_hashes[name] = snapshot(ROOT / name, limit)
    except (OSError, ValueError) as exc:
        source_hashes[name] = error(exc)
    _trace_event('SOURCE_END:' + name)
preservation = []
for item in BINDINGS['known_workers']:
    old = item['before']
    _trace_event('PROCESS_BEGIN:' + item['name'] + ':' + str(old['pid']))
    current = process(old['pid'], Path(item['lock_path']))
    _trace_event('PROCESS_END:' + item['name'] + ':' + str(old['pid']))
    held = positive(current) and all(current.get(key) == old.get(key) for key in (
        'pid', 'uid', 'ppid', 'pgrp', 'sid', 'birth_ticks', 'argv'))
    held = held and set(actual_locks(old)).issubset(actual_locks(current))
    preservation.append({'name': item['name'], 'before_pid': old['pid'], 'current': current,
                         'status': 'PRESERVED' if held else 'CHANGED_OR_UNVERIFIED_NOT_ABSENCE'})
try:
    enabled_raw, enabled_meta = snapshot(ROOT / 'venues.enabled', 4096)
    text = enabled_raw.decode('ascii')
    enabled = {**enabled_meta, 'text': text, 'known_enabled': [name for name in VENUES if name in text.replace(',', ' ').split()],
               'unknown_tokens': [name for name in text.replace(',', ' ').split() if name not in VENUES]}
except (OSError, ValueError, UnicodeError) as exc:
    enabled = error(exc)
before = BINDINGS.get('venues_before', {})
_trace_event('FUNDING_BEGIN')
try:
    funding = funding_data(before.get('funding', {}))
except (OSError, ValueError, KeyError, TypeError) as exc:
    funding = {'status': 'UNVERIFIED_BOUNDED_METADATA_ERROR', **error(exc)}
_trace_event('FUNDING_END')
packet = {'format': 1, 'kind': 'VENUES_BOUNDED_READONLY_RUNTIME', 'observed_started_utc': started,
          'observed_ms': time.time_ns() // 1000000, 'uid': os.getuid(),
          'loadavg': Path('/proc/loadavg').read_text().strip(), 'source': source_hashes,
          'venues_enabled': enabled, 'venues_owners': [_trace_venues_owner(name) for name in ('.venues-loop.lock', '.venues.lock')],
          'known_worker_preservation': preservation, 'known_worker_slots': len(preservation),
          'funding': funding, 'venues_log': _trace_known_log(before.get('venues_log', {})),
          'input_bindings': BINDINGS['evidence'], 'read_finished_utc': dt.datetime.now(dt.UTC).isoformat(),
          'qualification': 'Readonly bounded known paths/PIDs only; no signals, FLOCK acquisitions, environment, credentials, provider requests or product imports/tests. Unknown is not absence/free. Samples are not full historical coverage.'}
print(json.dumps(packet))
