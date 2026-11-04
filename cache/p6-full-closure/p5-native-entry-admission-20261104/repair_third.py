from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-entry-admission-20261104');p=out/'files/tests/unit/service/test_entry_admission.py';t=p.read_text(encoding='utf-8')
t=t.replace('                    "SELECT \'dispatch\',state FROM dispatch UNION ALL SELECT \'order\',state FROM \\\"order\\\""','                    "SELECT \'dispatch\',state FROM dispatch UNION ALL "\n                    "SELECT \'order\',state FROM \\\"order\\\""')
start=t.index('        original = one.runtime.clock');end=t.index('        assert (counts(one), counts(two)) == before',start)
t=t[:start]+'''        if foreign == "clock":
            bridge = bridge_for(one)
            original = one.runtime.clock

            async def case() -> None:
                async with bridge.admit(one.world.intents[0]) as admitted:
                    record = dispatch_data(admitted._prepared)
                    one.runtime.clock = two.runtime.clock
                    try:
                        with pytest.raises(InvalidCommit, match="OWNER_CHANGED"):
                            admitted.commit(record)
                    finally:
                        one.runtime.clock = original

            asyncio.run(case())
            assert not one.durable.repository._entry_leases
        else:
            with pytest.raises(InvalidCommit, match="OWNER_CHANGED"):
                NativeEntryAdmission(
                    two.runtime if foreign == "store" else one.runtime,
                    two.engine if foreign == "engine" else one.engine,
                    publication(two) if foreign == "publication" else publication(one),
                )
'''+t[end:]
p.write_bytes(t.encode('utf-8'))
s=(out/'static_second.py').read_text(encoding='utf-8').replace('ruff-second.json','ruff-third.json').replace('mypy-second.log','mypy-third.log').replace('mypy-second.json','mypy-third.json').replace('mypy-cache-second','mypy-cache-third');(out/'static_third.py').write_bytes(s.encode('utf-8'))
