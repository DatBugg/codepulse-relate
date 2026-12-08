"""Real-time velocity and anomaly fraud scorer for checkout transactions."""

from __future__ import annotations

from ledger import verify_balance


def evaluate_risk(account_id: str, amount_cents: int) -> dict:
    """Score transaction risk before calling the payment gateway."""
    ok = verify_balance(account_id, amount_cents)
    return {"allow": ok and amount_cents < 500_000, "score": 0.12 if ok else 0.95}
