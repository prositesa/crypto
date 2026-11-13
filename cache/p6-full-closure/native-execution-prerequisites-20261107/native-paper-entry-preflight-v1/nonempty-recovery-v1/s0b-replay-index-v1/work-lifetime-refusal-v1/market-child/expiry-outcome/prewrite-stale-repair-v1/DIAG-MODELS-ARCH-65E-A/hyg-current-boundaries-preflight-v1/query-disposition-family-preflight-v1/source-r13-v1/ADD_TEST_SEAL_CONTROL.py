from pathlib import Path
E=Path(__file__).parent;p=E/'candidate/tests/unit/service/test_native_paper_query_lifecycle.py'
(E/'TEST_REVIEWED_STATIC1.py').write_bytes(p.read_bytes())
t=p.read_text(encoding='utf-8')
t=t.replace('    assert len(cells) == len(methods)\n','    assert len(cells) == len(methods)\n    assert len({id(cell) for cell in cells}) == len(methods)\n',1)
t=t.replace('    assert not hasattr(native_paper, "_complete_native_query_dispositions")\n','''    assert all(
        not hasattr(native_paper, name)
        for name in (
            "_make_native_query_commit",
            "_make_native_query_release",
            "_make_native_query_cell",
            "_complete_native_query_dispositions",
        )
    )
''',1)
p.write_text(t,encoding='utf-8')
s=(E/'TEST_STATIC1.py').read_text(encoding='utf-8').replace("'raw-before-test-static1'","'raw-before-test-static2'").replace("'TEST_STATIC1.json'","'TEST_STATIC2.json'")
(E/'TEST_STATIC2.py').write_text(s,encoding='utf-8')
# Preserve the earlier independently valid source/body proof pins before refreshing changed controls.
(E/'SOURCE_PROJECTION_R2_PRE_TEST_SEAL_CONTROL.json').write_bytes((E/'SOURCE_PROJECTION_R2.json').read_bytes())
