from pathlib import Path
E=Path(__file__).parent;t=(E/'SOURCE_STATIC1.py').read_text(encoding='utf-8')
t=t.replace("files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py')","files=('tests/unit/service/test_native_paper_query_lifecycle.py',)")
t=t.replace("'raw-before-static1'","'raw-before-test-static1'").replace("'SOURCE_STATIC1.json'","'TEST_STATIC1.json'")
(E/'TEST_STATIC1.py').write_text(t,encoding='utf-8')
