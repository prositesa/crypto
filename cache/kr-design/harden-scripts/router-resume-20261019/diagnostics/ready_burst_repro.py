"""Genuine ready-queue burst diagnostic. Production source is read-only; no disk or live network."""
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path('/repo')
BASE = ROOT / '.cache/kr-design/harden-scripts/router-resume-20261019'
SOURCE = ROOT / '.cache/recorder/xv_tops.py'
EXPECTED = '46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859'
BUNDLE_SHA = '00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f'
sys.path.insert(0, str(ROOT / '.cache/recorder/tests/stub'))
import websockets
websockets.__version__ = '17.2'  # Offline transport is explicit; no WebSocket transport benchmark claim.
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED
spec = importlib.util.spec_from_file_location('production_diagnosed', SOURCE)
xv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xv)

def deny(event, args):
    if event in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo'}:
        raise AssertionError('network forbidden')
sys.addaudithook(deny)

def refused(*args, **kwargs):
    raise AssertionError('network or live lock forbidden')
xv.urllib.request.urlopen = xv.take_lock = refused
xv.log.disabled = True

class Files:
    def __init__(self): self.rows=[]
    def write(self, line, at_ms): self.rows.append(json.loads(line))
    def sync(self, force=False): pass
    def close(self): pass

class Names:
    async def accepted(self, venue, stop):
        return [row[venue] for row in xv.NAME_TABLE.values()]

class BurstSocket:
    def __init__(self, frames, target, yield_every):
        self.frames, self.target, self.yield_every = frames, target, yield_every
        self.count=0; self.finished=asyncio.Event(); self.response=type('Response',(),{'headers':{}})()
    async def __aenter__(self): return self
    async def __aexit__(self,*args): return False
    async def send(self,text): pass
    async def recv(self):
        if self.count == self.target:
            self.finished.set()
            await asyncio.Future()
        # Mitigation control only: production run_venue is never patched.
        if self.yield_every and self.count and self.count % self.yield_every == 0:
            await asyncio.sleep(0)
        raw=self.frames[self.count % len(self.frames)]
        self.count+=1
        return raw

async def case(frames, target, yield_every):
    wire=BurstSocket(frames,target,yield_every); files=Files(); sink=xv.Sink(files); stop=asyncio.Event()
    delays=[]; progress=[]; active=True
    async def sampler():
        while active:
            before=time.perf_counter(); await asyncio.sleep(.01); after=time.perf_counter()
            delays.append(max(0,(after-before-.01)*1000))
    async def sentinel():
        while active:
            await asyncio.sleep(.001); progress.append(wire.count)
    xv.websockets.connect=lambda *args,**kwargs:wire
    tasks=[asyncio.create_task(sampler()),asyncio.create_task(sentinel()),asyncio.create_task(xv.lag_reporter(sink,'binance',stop,every_s=.05)),asyncio.create_task(xv.flusher(sink,stop))]
    await asyncio.sleep(0)  # arm every timer before the ready-only receive loop starts
    started=time.perf_counter(); cpu=xv.cpu_seconds()
    tasks.append(asyncio.create_task(xv.run_venue('binance',Names(),sink,stop,xv.now_ms())))
    await asyncio.wait_for(wire.finished.wait(),10)
    delivery=time.perf_counter()-started
    await asyncio.sleep(.025)  # retain the delayed terminal sample, not just successful early ticks
    active=False; stop.set()
    for task in tasks:task.cancel()
    results=await asyncio.gather(*tasks,return_exceptions=True)
    sink.close(xv.now_ns())
    lag=[r for r in files.rows if r.get('lag')=='binance']
    processed=sum(r['frames'] for r in lag)+xv.LAG_FRAMES.get('binance',0)
    errors=[str(r) for r in results if isinstance(r,BaseException) and not isinstance(r,asyncio.CancelledError)]
    return {'yield_every_ready_frames':yield_every,'target':target,'received':wire.count,'production_count':processed,'delivery_s':delivery,'cpu_s':xv.cpu_seconds()-cpu,'sampler_count':len(delays),'sampler_p99_ms':xv.percentile(delays,99),'sampler_max_ms':max(delays),'progress_ticks_during_delivery':sum(0<n<target for n in progress),'production_lag_p99_ms':[r['loop_p99_ms'] for r in lag],'task_errors':errors,'top_rows':sum('bid' in r for r in files.rows)}

async def main():
    bundle_path=BASE/'harness-work/xv_replay_frames.json'
    raw=bundle_path.read_bytes(); assert hashlib.sha256(raw).hexdigest()==BUNDLE_SHA
    bundle=json.loads(raw); frames=[f['raw'] for f in bundle['venues']['binance']['frames']]
    results=[]
    for every in (0,16,64,256):
        result=await case(frames,30000,every); results.append(result)
        assert result['received']==result['production_count']==30000 and result['top_rows'] and not result['task_errors'],result
    assert results[0]['sampler_max_ms']>20 and results[0]['progress_ticks_during_delivery']==0,results[0]
    assert results[2]['progress_ticks_during_delivery']>0 and results[2]['sampler_max_ms']<results[0]['sampler_max_ms'],results[2]
    print(json.dumps({'source_sha256':EXPECTED,'bundle_sha256':BUNDLE_SHA,'python':sys.version,'transport':'offline test stub + ready-only genuine Binance raw frames','storage':'in-memory Files to exclude fsync as a cause in this diagnostic','cases':results,'limits':'Mechanism reproduction is not proof of actual live queue depth or sole cause; no live observations are waived.'},indent=2))

asyncio.run(main())
