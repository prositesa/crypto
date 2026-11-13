from pathlib import Path
E=Path(__file__).parent;t=(E/'SOURCE_STATIC1.py').read_text(encoding='utf-8').replace("'raw-before-static1'","'raw-before-static2'").replace("'SOURCE_STATIC1.json'","'SOURCE_STATIC2.json'")
(E/'SOURCE_STATIC2.py').write_text(t,encoding='utf-8')
