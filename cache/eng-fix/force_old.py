"""Scratch pytest plugin: force the old happy-eyeballs delay under the transport (mutation proof)."""
from trader.adapters.base.transport import ws_transport

_original = ws_transport._NoRedirectConnect.__init__


def _forced(self, *args, **kwargs):
    kwargs["happy_eyeballs_delay"] = 0.25
    _original(self, *args, **kwargs)


ws_transport._NoRedirectConnect.__init__ = _forced
