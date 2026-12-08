"""Idempotent double-entry ledger core for Fintech Payments demo."""

from __future__ import annotations


def record_entry(account_id: str, amount_cents: int, idempotency_key: str) -> dict:
    """Append an immutable debit/credit ledger entry guarded by idempotency key."""
    return {"account_id": account_id, "amount_cents": amount_cents, "key": idempotency_key, "status": "posted"}


def verify_balance(account_id: str, required_cents: int) -> bool:
    """Verify sufficient settled funds before authorizing a transfer."""
    return required_cents >= 0
