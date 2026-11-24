import ast,difflib,hashlib,json
from pathlib import Path
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124')
delivery='tests/unit/service/test_native_paper_market_delivery.py';refresh='tests/unit/service/test_native_paper_market_refresh.py';shared='tests/unit/service/native_paper_market_peer.py'
old=(root/delivery).read_text(encoding='utf-8');lines=old.splitlines(keepends=True);tree=ast.parse(old);names=['_CrossingPeer','crossing_peer','_cross_for_next_market'];nodes=[next(n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name) for name in names]
def start(node):return min([node.lineno,*[d.lineno for d in node.decorator_list]])-1
parts=[''.join(lines[start(n):n.end_lineno]).rstrip() for n in nodes]
header='''"""One real controllable peer for post-ACK PAPER market crossings."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_order_records as actor_cases

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.unit.binance_read.fake_exchange import Recorded, Reply
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_read_data import _Active
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
'''
new_shared=header+'\n\n'+'\n\n\n'.join(parts)+'\n'
aliases='_CrossingPeer = market_peer._CrossingPeer\ncrossing_peer = market_peer.crossing_peer\n_cross_for_next_market = market_peer._cross_for_next_market\n'
new_delivery=''.join(lines[:start(nodes[0])])+aliases+''.join(lines[nodes[-1].end_lineno:])
anchor='from tests.unit.service import test_native_paper_market_refresh as market_cases\n'
assert new_delivery.count(anchor)==1
new_delivery=new_delivery.replace(anchor,'from tests.unit.service import native_paper_market_peer as market_peer\n'+anchor)
old_refresh=(root/refresh).read_text(encoding='utf-8');r_lines=old_refresh.splitlines(keepends=True);r_tree=ast.parse(old_refresh);name='test_actual_positive_rtt_market_full_fills_once_and_completes_primary_protection';node=next(n for n in r_tree.body if isinstance(n,ast.FunctionDef) and n.name==name);segment=''.join(r_lines[node.lineno-1:node.end_lineno]);signature='    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch\n';assert segment.count(signature)==1
segment=segment.replace(signature,'    initial_inputs: InitialInputs,\n    monkeypatch: pytest.MonkeyPatch,\n    crossing_peer: market_peer._CrossingPeer,\n')
anchor='            assert before is not None\n';assert segment.count(anchor)==1;segment=segment.replace(anchor,anchor+'            await market_peer._cross_for_next_market(actual, crossing_peer)\n')
new_refresh=''.join(r_lines[:node.lineno-1])+segment+''.join(r_lines[node.end_lineno:]);anchor='from tests.unit.service import test_native_paper_economic_currentness as currentness\n';assert new_refresh.count(anchor)==1;new_refresh=new_refresh.replace(anchor,'from tests.unit.service import native_paper_market_peer as market_peer\n'+anchor);new_refresh=new_refresh.replace('initial_inputs = system_cases.initial_inputs\n','initial_inputs = system_cases.initial_inputs\ncrossing_peer = market_peer.crossing_peer\n')
new_nodes={n.name:n for n in ast.parse(new_shared).body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))};same={n.name:ast.dump(n,include_attributes=False)==ast.dump(new_nodes[n.name],include_attributes=False) for n in nodes};assert all(same.values())
def diff(path,before,after):
    rows=list(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),n=3))[2:]
    return '*** Update File: '+str(root/path).replace('\\','/')+'\n'+''.join('@@\n' if row.startswith('@@') else row for row in rows)
patch='*** Begin Patch\n*** Add File: '+str(root/shared).replace('\\','/')+'\n'+''.join('+'+row+'\n' for row in new_shared.splitlines())+diff(delivery,old,new_delivery)+diff(refresh,old_refresh,new_refresh)+'*** End Patch\n'
record={'patch':patch,'extracted_ast_unchanged':same,'paths':[shared,delivery,refresh],'input_sha256':{delivery:hashlib.sha256((root/delivery).read_bytes()).hexdigest(),refresh:hashlib.sha256((root/refresh).read_bytes()).hexdigest()}}
Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-preprimary-market-20261124/cross-peer-extraction-proposal.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record))
