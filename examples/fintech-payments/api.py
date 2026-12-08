"""Public Fintech Payments REST API exposing checkout and refund endpoints."""

from __future__ import annotations

from fastapi import FastAPI

from checkout_service import process_checkout
from ledger import record_entry

app = FastAPI(title="Fintech Payments Demo")


@app.post("/api/v1/checkout")
def api_checkout(account_id: str, token_id: str, amount_cents: int, idempotency_key: str) -> dict:
    """Execute a customer checkout with fraud screening and idempotent ledger commit."""
    return process_checkout(account_id, token_id, amount_cents, idempotency_key)


@app.post("/api/v1/refunds")
def api_refund(account_id: str, amount_cents: int, idempotency_key: str) -> dict:
    """Post a compensating refund entry into the immutable ledger."""
    return record_entry(account_id, -abs(amount_cents), idempotency_key)
