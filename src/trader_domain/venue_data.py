"""Local Core request DATA after the caller's original authority checks.

The full authoritative request remains with its caller. This projection grants
no permission and preserves the original native fields apart from the envelope.
"""

from trader_domain.venue_models import AlgoRequest, OrderRequest


def core_request_data[Request: (OrderRequest, AlgoRequest)](request: Request) -> Request:
    """Project an original native request without rewriting its authoritative source."""
    fields = {name: getattr(request, name) for name in type(request).model_fields}
    fields["envelope"] = None
    return type(request).model_validate(fields, strict=True)
