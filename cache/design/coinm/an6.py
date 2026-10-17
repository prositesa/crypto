import json
from collections import Counter, defaultdict
st_by = defaultdict(Counter); sizes = defaultdict(list); cm_syms = defaultdict(set); keys = defaultdict(Counter)
msgs_by = defaultdict(list)
for line in open('out/ws_c6_all_dump.jsonl', encoding='utf-8'):
    m = json.loads(line)
    name, data = m['stream'], m['data']
    items = data if isinstance(data, list) else [data]
    if name == '!forceOrder@arr':
        items = [data]
    for it in items:
        st = it.get('st')
        st_by[name][st] += 1
        sym = it.get('s') or (it.get('o') or {}).get('s')
        if st == 2 or (sym and ('_PERP' in sym or '_2' in sym)): cm_syms[name].add(sym)
        for k in it.keys(): keys[name][k] += 1
    if isinstance(data, list):
        sizes[name].append(len(data))
        msgs_by[name].append((data[0].get('E'), Counter(i.get('st') for i in data)))
for n in st_by:
    print(n, 'st counts', dict(st_by[n]), 'entries per msg', (min(sizes[n]), max(sizes[n])) if sizes[n] else '-', 'CM symbols', len(cm_syms[n]), sorted(cm_syms[n])[:6])
print()
print('!markPrice@arr@1s per message composition (E, st counts):')
for e, c in msgs_by['!markPrice@arr@1s'][:8]: print('  ', e, dict(c))
print('keys !bookTicker', dict(keys['!bookTicker']))
print('keys !miniTicker', dict(keys['!miniTicker@arr']))
# which cm symbols appear in !markPrice@arr@1s
cmset = set()
umset = set()
for line in open('out/ws_c6_all_dump.jsonl', encoding='utf-8'):
    m = json.loads(line)
    if m['stream'] == '!markPrice@arr@1s':
        for it in m['data']:
            (cmset if it['st'] == 2 else umset).add(it['s'])
print('markPrice@arr@1s distinct UM', len(umset), 'CM', len(cmset), sorted(cmset)[:5])
# bookTicker CM
cm_bt = Counter(json.loads(l)['data']['s'] for l in open('out/ws_c6_all_dump.jsonl', encoding='utf-8') if json.loads(l)['stream']=='!bookTicker' and json.loads(l)['data'].get('st')==2)
print('!bookTicker CM rows', sum(cm_bt.values()), cm_bt.most_common(5))
