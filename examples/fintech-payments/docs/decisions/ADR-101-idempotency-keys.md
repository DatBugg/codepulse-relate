# ADR-101: Mandatory Idempotency Keys on All Ledger Writes

- **ID:** ADR-101
- **Status:** Accepted
- **Date:** 2026-12-08
- **Applies-To:** ledger.py, stripe_gateway.py, checkout_service.py, api.py

## Decision
Every payment capture and refund must carry a client-generated `idempotency_key` propagated all the way into `ledger.py` to prevent double-charging on network retries.
