from pathlib import Path
from tests.architecture.rules.scope import scan_scope_law
from tests.architecture.rules.money import scan_money_floats
from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
from tests.architecture.rules.clock import scan_host_clock
from tests.architecture.rules.encoding import scan_encodings
from tests.architecture.rules.sources import label_of, parse_source

mine = [
    "src/trader_domain/clock.py", "src/trader_domain/outcomes.py", "src/trader_domain/exchange_models.py",
    "src/trader/adapters/base/capabilities.py", "src/trader/adapters/base/interface.py",
    "src/trader/adapters/base/readonly.py",
]
for rel in mine:
    path = Path(rel).resolve()
    tree = parse_source(path.read_bytes(), label_of(path))
    for name, scan in (("scope", scan_scope_law), ("money", scan_money_floats), ("hyg", scan_import_time_state), ("clock", scan_host_clock), ("enc", scan_encodings)):
        for f in scan(tree, label_of(path)):
            print(name, f.render())
    for f in scan_suppressions(path.read_text(encoding="utf-8"), label_of(path)):
        print("noqa", f.render())
