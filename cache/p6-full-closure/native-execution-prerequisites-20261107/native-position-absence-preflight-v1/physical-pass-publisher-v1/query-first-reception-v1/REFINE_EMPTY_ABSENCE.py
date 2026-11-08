import ast
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
path = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/src/trader/sys/service/recon_runtime.py'
text = path.read_text(encoding='utf-8')
tree = ast.parse(text)
node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_closed_native_position_obligations')
replacement = '''    def _closed_native_position_obligations(  # noqa: C901 -- Keep every actual empty-obligation condition explicit.
        self,
        before: PositionRow,
        physical: _NativeLocalResult,
        read: ReadSet,
        guards: tuple[tuple[VenueScope, GuardWorkSnapshot], ...],
    ) -> None:
        """Accept a real empty census; nonzero closure awaits its actual producer.

        Legacy CLOSED flags and a Cover status do not replace the original
        native trade/SYSTEM closure supplier. No reduced==filled policy is added.
        """
        scope = VenueScope(book=before.book, venue_id=before.venue_id, segment=before.venue)
        key = InstrumentKey(before.venue, before.symbol)
        inventory, local = physical.inventory, physical.local
        packet = read.segment(scope)
        if before.signed_qty != 0:
            raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")
        if (
            packet is None
            or packet.fills is None
            or not packet.fills.complete
            or not packet.fills.result.outcome.data_trustworthy
            or packet.fills.result.snapshot is None
            or any(work.queued or work.active or work.uncertain or work.faulted for _, work in guards)
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.guard_jobs
            )
            or any(
                quarantine.binding.scope == scope
                and quarantine.binding.key == key
                and quarantine.entry_hold
                for quarantine in local.quarantines
            )
        ):
            raise NativeReconHeldError("RECON_ABSENCE_UNRESOLVED_WORK")
        orders = tuple(row for row in inventory.orders if row.scope == scope and row.key == key)
        terminal = {OrderState.FILLED, OrderState.CANCELED, OrderState.REJECTED, OrderState.EXPIRED}
        if any(row.state not in terminal or row.pending_op is not PendingOp.NONE for row in orders):
            raise NativeReconHeldError("RECON_ABSENCE_ORDER_OBLIGATION_OPEN")
        clients = {row.client_id for row in orders}
        if any(
            row.venue is before.venue and row.symbol == before.symbol and row.client_id not in clients
            for row in inventory.ownership.dispatches
        ):
            raise NativeReconHeldError("RECON_ABSENCE_DISPATCH_OBLIGATION_UNKNOWN")
        if (
            any(trade.scope == scope and trade.key == key for trade in local.trades)
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.ownership.trades
            )
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.ownership.trade_legs
            )
        ):
            raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")
        if (
            any(order.cumulative_quantity != 0 for order in orders)
            or any(
                row.venue is before.venue and row.symbol == before.symbol
                for row in inventory.fills
            )
            or any(fill.key == key for fill in packet.fills.result.snapshot)
        ):
            raise NativeReconHeldError("RECON_ABSENCE_FILL_OBLIGATION_OPEN")
        for pending in physical.algo_pending:
            if any(
                step[0].scope == scope and step[0].key == key and step[3]
                for step in pending.checkpoint.effect_steps
            ):
                raise NativeReconHeldError("RECON_ABSENCE_EXTERNAL_EFFECT_UNRESOLVED")
        desk = self._desks.get(scope)
        if desk is None:
            raise NativeReconHeldError("RECON_ABSENCE_ACTUAL_DESK_REQUIRED")
        if any(cover.trade.key == key for cover in desk.covers()):
            raise NativeReconHeldError("RECON_ABSENCE_NATIVE_CLOSURE_PRODUCER_REQUIRED")
'''
lines = text.splitlines(keepends=True)
text = ''.join(lines[:node.lineno - 1]) + replacement + '\n' + ''.join(lines[node.end_lineno:])
ast.parse(text)
path.write_text(text, encoding='utf-8', newline='\n')
