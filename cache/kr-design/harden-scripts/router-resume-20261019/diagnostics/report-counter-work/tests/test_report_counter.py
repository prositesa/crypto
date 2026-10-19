"""Two real receive/report windows must keep the receiver's counter identity.

Genuine unchanged raw book frames; no network, main, live locks or wall-time wait.
"""
import asyncio
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'stub'))
sys.path.insert(0,str(HERE.parent))
import xv_tops as xv
from tests.test_xv_tops import FakeFiles,FixedCheck


class TwoWindowWire:
    def __init__(self,frames):
        self.frames=frames;self.count=0;self.first_count=1200;self.total=3000;self.first_paused=False
        self.first=asyncio.Event();self.resume=asyncio.Event();self.done=asyncio.Event()
        self.response=type('Response',(),{'headers':{}})()
    async def __aenter__(self):return self
    async def __aexit__(self,*args):return False
    async def send(self,raw):pass
    async def recv(self):
        if self.count==self.first_count and not self.first_paused:
            self.first_paused=True;self.first.set();await self.resume.wait()
        if self.count==self.total:
            self.done.set();await asyncio.Future()
        raw=self.frames[self.count%len(self.frames)];self.count+=1
        return raw


class ReportCounterTests(unittest.TestCase):
    def test_same_receiver_records_nonzero_frames_and_bytes_in_two_reports(self):
        frames=[row['raw'] for row in json.loads((HERE.parent/'test-inputs/ready-burst-frames.json').read_bytes())['books']]
        async def run():
            wire=TwoWindowWire(frames);stop=asyncio.Event();sink=xv.Sink(FakeFiles())
            counts={'binance':[0,0],'bybit':[7,11]};untouched=counts['bybit']
            # Accelerated receive clocks give each report a genuine600s raw-time
            # window while both phases use the same running connection/counter.
            def clock():
                return 1_792_412_910_000_000_000+min(wire.count,1200)*500_000_000+max(0,wire.count-1200)*1_000_000_000//3
            with mock.patch.object(xv,'COUNTS',counts),mock.patch.object(xv,'LAG_FRAMES',{}), \
                 mock.patch.object(xv.websockets,'connect',lambda *a,**k:wire), \
                 mock.patch.object(xv,'now_ns',clock), \
                 mock.patch.object(xv.log,'info') as info:
                task=asyncio.create_task(xv.run_venue('binance',FixedCheck([row['binance'] for row in xv.NAME_TABLE.values()]),sink,stop,1))
                try:
                    await asyncio.wait_for(wire.first.wait(),5)
                    receiver_ref=counts['binance']
                    first_expected_bytes=sum(len(frames[i%len(frames)]) for i in range(1200))
                    self.assertEqual(counts['binance'],[1200,first_expected_bytes])
                    xv.report(sink,'binance',600,1,xv.now_ns())
                    wire.resume.set()
                    await asyncio.wait_for(wire.done.wait(),5)
                    xv.report(sink,'binance',600,1,xv.now_ns())
                    reports=[call.args for call in info.call_args_list if call.args[0].startswith('traffic over')]
                    result={'reports':reports,'received':wire.count,'processed':xv.LAG_FRAMES['binance'],
                      'same_ref':counts['binance'] is receiver_ref,'reset':counts['binance'][:],
                      'other_unchanged':counts['bybit'] is untouched and counts['bybit']==[7,11]}
                finally:
                    stop.set();task.cancel();await asyncio.gather(task,return_exceptions=True);sink.close(xv.now_ns())
            return result
        result=asyncio.run(run())
        self.assertEqual((result['received'],result['processed']),(3000,3000))
        self.assertEqual(len(result['reports']),2)
        self.assertEqual([row[3] for row in result['reports']],[2,3])
        second_bytes=sum(len(frames[i%len(frames)]) for i in range(1200,3000))
        self.assertAlmostEqual(result['reports'][1][4],second_bytes/600/1000)
        self.assertTrue(all(row[5]>0 for row in result['reports']))
        self.assertTrue(result['same_ref']);self.assertEqual(result['reset'],[0,0])
        self.assertTrue(result['other_unchanged'])

    def test_report_before_any_receiver_preserves_silent_gap_and_creates_zero_counter(self):
        files=FakeFiles();sink=xv.Sink(files)
        with mock.patch.object(xv,'COUNTS',{}),mock.patch.object(xv.log,'info'),mock.patch.object(xv.log,'error') as error:
            xv.report(sink,'binance',600,10,20_000_000)
            ref=xv.COUNTS['binance']
            xv.report(sink,'binance',600,20,30_000_000)
            self.assertEqual(xv.COUNTS['binance'],[0,0])
            self.assertEqual(ref,[0,0]);self.assertEqual(error.call_count,2)
        self.assertEqual([(row['gap'],row['why']) for row in files.lines],[('binance','silent')]*2)


if __name__=='__main__':unittest.main()
