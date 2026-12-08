# ADR-102: Zero Raw Card PANs Outside Tokenization Adapter

- **ID:** ADR-102
- **Status:** Accepted
- **Date:** 2026-12-08
- **Applies-To:** stripe_gateway.py, checkout_service.py, api.py

## Decision
Checkout and API layers may only pass opaque `token_id` references; raw card numbers are strictly forbidden to keep services out of PCI-DSS Level 1 scope.
