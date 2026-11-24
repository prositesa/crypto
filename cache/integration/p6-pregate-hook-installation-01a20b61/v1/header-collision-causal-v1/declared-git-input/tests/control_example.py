"""Declared tool-control docstring.
++ b/tests/decoy.py
"""
from trader_domain.venue_models import AlgoRequest

def unchanged():
    return 1

# unchanged1
# unchanged2
# unchanged3
# unchanged4
# unchanged5
# unchanged6
# unchanged7
# unchanged8

def project(request: AlgoRequest):
    fields = request.model_dump(mode="python")
    return AlgoRequest.model_validate(fields, strict=True)
