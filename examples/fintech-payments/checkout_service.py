"""Checkout orchestrator coordinating fraud checks, card charges, and ledger commits."""

from __future__ import annotations

from fraud_detector import evaluate_risk
from ledger import verify_balance
from stripe_gateway import charge_token


def process_checkout(account_id: str, token_id: str, amount_cents: int, idempotency_key: str) -> dict:
    """Run fraud check, verify funds, and execute idempotent payment capture."""
    risk = evaluate_risk(account_id, amount_cents)
    if not risk["allow"] or not verify_balance(account_id, amount_cents):
        return {"status": "declined", "risk": risk}
    return charge_token(token_id, amount_cents, idempotency_key)
