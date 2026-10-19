"""Bounded offline CPU estimate of the exact frozen87 lag-report expression.

Read-only source/genuine fixture; no network, main, lock, filesystem sink or source hook.
Local Linux timing is not ARM/live causality or acceptance evidence.
"""
import ast
import gc
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import statistics
import sys
import time

ROOT=Path('/repo')
BASE=ROOT/'.cache/kr-design/harden-scripts/router-resume-20261019'
SOURCE=ROOT/'.cache/recorder/xv_tops.py'
SOURCE_SHA='87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'
BUNDLE=BASE/'harness-work/xv_replay_frames.json'
BUNDLE_SHA='00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f'
raw=SOURCE.read_bytes();assert hashlib.sha256(raw).hexdigest()==SOURCE_SHA
sys.path.insert(0,str(ROOT/'.cache/recorder/tests/stub'))
spec=importlib.util.spec_from_file_location('frozen_statistics',SOURCE)
xv=importlib.util.module_from_spec(spec);spec.loader.exec_module(xv)
function=next(node for node in ast.parse(raw).body if isinstance(node,ast.AsyncFunctionDef) and node.name=='lag_reporter')
assignment=next(node for node in ast.walk(function) if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='symbols' for t in node.targets))
expression=compile(ast.Expression(assignment.value),'<exact-production-symbol-comprehension>','eval')
expression_hash=hashlib.sha256(ast.dump(assignment.value,include_attributes=False).encode()).hexdigest()
bundle_raw=BUNDLE.read_bytes();assert hashlib.sha256(bundle_raw).hexdigest()==BUNDLE_SHA
frames=json.loads(bundle_raw)['venues']['binance']['frames']
observations=[]
for frame in frames:
    message=json.loads(frame['raw']);data=message.get('data',message)
    if data.get('e')=='bookTicker':
        observations.append((data['s'],frame['rt_ns']/1e6-data['T']))
assert {symbol for symbol,value in observations}=={row['binance'] for row in xv.NAME_TABLE.values()}
def build(count,shuffled):
    values={}
    for index in range(count):
        symbol,value=observations[index%len(observations)]
        values.setdefault(symbol,[]).append(value+0.0) # fresh floats, as in real Sink.top
    if shuffled:
        rng=random.Random(5701)
        for items in values.values():rng.shuffle(items)
    return values
class Files:
    def __init__(self):self.rows=0;self.bytes=0
    def write(self,line,at_ms):self.rows+=1;self.bytes+=len(line)
def denied(event,args):
    if event in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','fcntl.flock'}:
        raise AssertionError('offline computation only')
sys.addaudithook(denied)
results=[]
for count in (40000,64393,85000,90000):
    for shuffled in (False,True):
        durations=[];cpu=[];total=[];distributions=None
        for repeat in range(12):
            files=Files();sink=xv.Sink(files);sink.latency=build(count,shuffled)
            assert sum(map(len,sink.latency.values()))==count
            if distributions is None:distributions={key:len(value) for key,value in sorted(sink.latency.items())}
            begin=time.perf_counter_ns();cpu_before=time.process_time_ns()
            symbols=eval(expression,{'_ms':xv._ms,'percentile':xv.percentile,'sink':sink})
            sorted_at=time.perf_counter_ns()
            # JSON/sink CPU is included separately; no fake filesystem/fsync timing.
            sink.lag({'lag':'binance','loop_p99_ms':0,'loop_max_ms':0,'frames':count,'cpu_s':0,
                      'symbols':symbols,'rt_ns':1_792_419_000_000_000_000})
            ended=time.perf_counter_ns()
            durations.append((sorted_at-begin)/1e6);total.append((ended-begin)/1e6)
            cpu.append((time.process_time_ns()-cpu_before)/1e6)
            assert sink.latency=={} and files.rows==1 and set(symbols)==set(distributions)
        results.append({'latency_values':count,'arrangement':'deterministic_shuffled_genuine_values' if shuffled else 'repeated_genuine_capture_order',
          'symbols':distributions,'repeats':12,'sort_expression_ms':{'min':min(durations),'median':statistics.median(durations),'max':max(durations),'samples':durations},
          'sort_plus_json_sink_ms':{'median':statistics.median(total),'max':max(total)},
          'cpu_ms':{'median':statistics.median(cpu),'max':max(cpu)}})
print(json.dumps({'schema':1,'python':sys.version,'source_sha256':SOURCE_SHA,'bundle_sha256':BUNDLE_SHA,
  'expression_ast_sha256':expression_hash,'genuine_capture_book_observations':len(observations),'gc_enabled':gc.isenabled(),
  'cases':results,'scope':'Local pinned Linux/x86 CPU estimate only. Exact production symbols comprehension AST and percentile/_ms/take_latency, fresh float lists and real JSON Sink.lag with memory Files. No ARM scaling assumption, disk/guard/transport/other callbacks or live causality/acceptance claim. 40–90k workloads repeat genuine captured latency values; shuffled variants change only arrival ordering outside the timer. Construction is excluded; expression cleanup is included.'},indent=2))
