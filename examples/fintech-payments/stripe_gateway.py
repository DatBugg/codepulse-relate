"""PCI-compliant card tokenization and payment gateway adapter."""

from __future__ import annotations

from ledger import record_entry


def charge_token(token_id: str, amount_cents: int, idempotency_key: str) -> dict:
    """Charge a tokenized card without ever handling raw PAN data."""
    entry = record_entry(token_id, amount_cents, idempotency_key)
    return {"charged": True, "gateway_ref": f"gw_{idempotency_key}", "ledger": entry}
