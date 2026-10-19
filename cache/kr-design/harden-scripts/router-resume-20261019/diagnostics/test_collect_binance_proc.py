"""Pure parser/cadence/PID/isolation controls; no router access."""
import ast
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('proc_collector',HERE/'collect_binance_proc.py')
collector=importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)
ns={'__name__':'offline_unit'}
exec(compile(collector.REMOTE,'<remote-sampler>','exec'),ns)


def stat_text(start=321):
    fields=['0']*42
    for index,value in ((0,'R'),(11,'123'),(12,'45'),(17,'2'),(19,str(start)),(36,'7'),(39,'8')):
        fields[index]=value
    return '99 (name with ) brackets) '+' '.join(fields)


class ProcSamplerTests(unittest.TestCase):
    def test_proc_stat_exact_field_positions(self):
        got=ns['stat_fields'](stat_text())
        self.assertEqual(got,{'state':'R','utime_ticks':123,'stime_ticks':45,'threads':2,
                            'start_ticks':321,'processor':7,'blkio_ticks':8})

    def test_sched_and_io_unknowns_do_not_become_zero(self):
        self.assertEqual(ns['sched_fields']('123 456 7')['runqueue_wait_ns'],456)
        with self.assertRaises(ValueError):ns['sched_fields']('0 0')
        with self.assertRaises(ValueError):ns['io_fields']('syscw: 0\n')
        old=ns['read']
        try:
            ns['read']=lambda *args:{'available':False,'error':'PermissionError','errno':13}
            got=ns['parsed']('/proc/99/io',4096,ns['io_fields'])
            self.assertFalse(got['available']);self.assertNotIn('value',got)
        finally:ns['read']=old

    def test_syscall_only_emits_number_and_fsync_fd(self):
        got=ns['syscall_fields']('82 0x9 PRIVATE_REGISTER PRIVATE_POINTER','aarch64')
        self.assertEqual(got,{'state':'kernel','number':82,'name':'fsync','fd':9})
        self.assertNotIn('PRIVATE',json.dumps(got))
        self.assertIsNone(ns['syscall_fields']('64 PRIVATE_REGISTER','aarch64')['fd'])
        self.assertIsNone(ns['syscall_fields']('82 0x9 PRIVATE_POINTER','x86_64')['name'])
        self.assertEqual(ns['syscall_fields']('running','aarch64')['state'],'running')

    def test_pid_identity_checked_before_and_after_every_sample(self):
        old=ns['read'];calls=[];stats=iter((stat_text(),stat_text(322)))
        def fake(path,cap):
            calls.append(str(path));name=Path(path).name
            values={'schedstat':'1 2 3','wchan':'0','io':'\n'.join(key+': 0' for key in
                    ('rchar','wchar','syscr','syscw','read_bytes','write_bytes','cancelled_write_bytes')),
                    'syscall':'running'}
            return {'available':True,'text':next(stats) if name=='stat' else values[name]}
        try:
            ns['read']=fake
            result=ns['observe'](99,321,'aarch64',Path('/data/tape/xv/binance/2026-10-19.jsonl'))
            self.assertFalse(result['identity_ok'])
            self.assertEqual(sum(Path(path).name=='stat' for path in calls),2)
            calls.clear();ns['read']=lambda *args:{'available':True,'text':stat_text(999)}
            result=ns['observe'](99,321,'aarch64',Path('/data/tape/xv/binance/2026-10-19.jsonl'))
            self.assertFalse(result['identity_ok']);self.assertNotIn('io',result)
        finally:ns['read']=old

    def test_deadline_skips_missed_slots_without_catchup_bursts(self):
        self.assertEqual(ns['next_deadline'](0,67_000_000),(80_000_000,3))
        self.assertEqual(ns['next_deadline'](80_000_000,81_000_000),(100_000_000,0))

    def test_lag_range_exactness_and_incomplete_tail(self):
        old=json.dumps({'lag':'binance','rt_ns':90}).encode()+b'\n'
        new=json.dumps({'lag':'binance','rt_ns':110}).encode()+b'\n'
        with tempfile.TemporaryDirectory(dir=HERE,prefix='.proc-test-') as tmp:
            path=Path(tmp)/'fixed.jsonl';path.write_bytes(old+new)
            result=ns['read_lags'](path,7,len(old+new),1024,100)
            self.assertTrue(result['complete']);self.assertEqual(len(result['rows']),1)
            self.assertEqual(result['rows'][0]['byte_start'],len(old))
            self.assertFalse(ns['read_lags'](path,0,len(old+new)-1,1024,100)['complete'])
            self.assertFalse(ns['read_lags'](path,0,len(old+new),1,100)['complete'])
            self.assertFalse(ns['read_lags'](path,0,len(old+new)+1,1024,100)['complete'])

    def test_remote_has_no_mutating_tool_and_frozen_duration(self):
        tree=ast.parse(collector.REMOTE)
        forbidden={'write','write_text','write_bytes','unlink','mkdir','remove','rmdir','rename',
                   'kill','system','Popen','run','chmod','chown','flock','connect','bind'}
        for node in ast.walk(tree):
            if isinstance(node,ast.Call):
                name=node.func.attr if isinstance(node.func,ast.Attribute) else getattr(node.func,'id','')
                self.assertNotIn(name,forbidden)
        self.assertEqual(ns['PERIOD_NS'],20_000_000)
        self.assertEqual(ns['DURATION_NS'],30_000_000_000)
        self.assertIn("P('/data/tape/.xv-binance.lock')",collector.REMOTE)
        self.assertIn("if initial_hash!=SOURCE_SHA",collector.REMOTE)


if __name__=='__main__':unittest.main()
