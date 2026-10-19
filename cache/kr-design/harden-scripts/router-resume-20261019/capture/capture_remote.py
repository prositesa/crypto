"""Read-only public WS capture. Run on router via Python stdin; writes stdout only."""
import asyncio
import datetime as dt
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import websockets

SOURCE = Path('/data/recorder/xv_tops.py')
DURATION_S = 10.0
EXPECTED_SHA256 = '46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859'
source_bytes = SOURCE.read_bytes()
source_sha256 = hashlib.sha256(source_bytes).hexdigest()
if source_sha256 != EXPECTED_SHA256:
    raise SystemExit('deployed source hash differs from accepted capture source')
if websockets.__version__ != '17.2':
    raise SystemExit('websockets17.2 required')

# -B prevents import cache writes. The source has no import-time file/lock/network actions.
spec = importlib.util.spec_from_file_location('_xv_public_capture_source', SOURCE)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


async def capture(venue):
    symbols = sorted(row[venue] for row in module.NAME_TABLE.values())
    feed = module.FEEDS[venue](symbols)
    sent = feed.subscribe_messages()
    options = dict(module.WS_OPTIONS)
    options['compression'] = None
    options['open_timeout'] = 12
    records = []
    meta = {'venue': venue, 'symbols': symbols, 'url': feed.url,
            'subscriptions': sent, 'duration_requested_s': DURATION_S,
            'options': options, 'connect_requested_at': utc(), 'errors': []}
    try:
        async with websockets.connect(feed.url, **options) as ws:
            meta['connected_at'] = utc()
            meta['response_extensions'] = ws.response.headers.get('Sec-WebSocket-Extensions')
            for text in sent:
                await ws.send(text)
            began = time.monotonic()
            meta['receive_started_at'] = utc()
            while True:
                left = DURATION_S - (time.monotonic() - began)
                if left <= 0:
                    break
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=left)
                except asyncio.TimeoutError:
                    break
                if not isinstance(raw, str):
                    raise TypeError('binary public WS frame: text-only capture refused')
                records.append({'rt_ns': time.time_ns(), 'mono_ns': time.monotonic_ns(), 'raw': raw})
            meta['receive_elapsed_s'] = time.monotonic() - began
            meta['receive_ended_at'] = utc()
    except Exception as exc:
        meta['errors'].append({'type': type(exc).__name__, 'text': str(exc)[:1000]})
    meta['frame_count'] = len(records)
    meta['raw_utf8_bytes'] = sum(len(row['raw'].encode('utf-8')) for row in records)
    meta['receive_frames_per_s'] = len(records) / meta['receive_elapsed_s'] if meta.get('receive_elapsed_s') else None
    return meta, records


async def main():
    started = utc()
    results = await asyncio.gather(*(capture(venue) for venue in module.VENUES))
    # Network collection is complete before serialization; stdout goes directly to the laptop.
    print(json.dumps({'kind': 'capture_meta', 'started_at': started, 'ended_at': utc(),
                      'router_source': str(SOURCE), 'router_source_sha256': source_sha256,
                      'websockets_version': websockets.__version__, 'name_table': module.NAME_TABLE,
                      'no_router_file_writes': True, 'compression': None,
                      'venues': [meta for meta, _ in results]}, separators=(',', ':')))
    for meta, records in results:
        for i, row in enumerate(records):
            print(json.dumps({'kind': 'frame', 'venue': meta['venue'], 'source_index': i, **row},
                             ensure_ascii=False, separators=(',', ':')))


asyncio.run(main())
