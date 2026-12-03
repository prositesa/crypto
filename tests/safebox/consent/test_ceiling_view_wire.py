"""The SafeBox exposes its original complete ceiling view with verifiable ledger bytes."""

import hashlib
import json
from pathlib import Path

from tests.safebox.consent.support import book
from tests.safebox.gate.wirepeer import lease_for
from trader_safebox import wire
from trader_safebox.consent.acts import CeilingsGet


def test_getter_preserves_original_view_and_hash_inputs(tmp_path: Path) -> None:
    with book(tmp_path) as state:
        peer, lease = lease_for("sbox.sock", "core")
        try:
            getter = CeilingsGet(state.consent)
            original = state.consent.ceilings.current()
            old = getter(lease, {})
            answer = getter(lease, {"view": True})
            assert answer is not None
            assert old is not None
            assert set(old) == {"numbers", "effective", "sha256", "version"}
            assert old["effective"] == {
                "brain_charter_max_bytes": state.consent.ceilings.charter_max_bytes()
            }
            assert set(answer) == {"view", "numbers", "constants"}
            assert answer["view"] == json.loads(wire.encode(original))
            canonical = json.dumps(
                {"numbers": answer["numbers"], "constants": answer["constants"]},
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("ascii")
            assert hashlib.sha256(canonical).hexdigest() == original.sha256
            view = answer["view"]
            assert isinstance(view, dict)
            assert view["as_of_ns"] == original.as_of_ns
            state.clock.advance(1_000_000_000)
            assert getter(lease, {"view": True}) == answer
            assert getter(lease, {"view": 1}) is None
        finally:
            peer.close()
            lease.close()
