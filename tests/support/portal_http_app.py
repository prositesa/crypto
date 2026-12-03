"""Ordinary-UID ASGI fixture; no native portal launch or custody authority."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_dash.app import _HTTP, _framework

if TYPE_CHECKING:
    from fastapi import FastAPI

    from trader_dash.core import PortalCoreClient
    from trader_dash.security import PortalSecurity


def compose_http_app(security: PortalSecurity, client: PortalCoreClient) -> FastAPI:
    """Use the real HTTP component with explicitly owned test custody and Core."""
    return _framework(_HTTP(security, client))
