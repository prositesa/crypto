import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO/.cache/kr-design/kraken-api')
for name in ('live/ws-probe.json','live/ws_errors_and_book_sol.json','fixtures/ws_public_session.json'):
    obj=json.loads((root/name).read_text(encoding='utf-8'))
    print(name, 'root', list(obj)[:20] if isinstance(obj,dict) else type(obj).__name__)
    if isinstance(obj,dict) and 'samples' in obj:
        for key,value in obj['samples'].items():
            if 'book' in key:
                print(key, 'keys',list(value),'sides',len(value.get('bids',[])),len(value.get('asks',[])))
        print('book_replay', obj.get('book_replay'))
    if isinstance(obj,list):
        for entry in obj[:3]:
            print('entry keys',list(entry))
