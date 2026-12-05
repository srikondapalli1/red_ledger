"""Sample founder AP bot demonstrating the one-line pay_vendor fix."""

from __future__ import annotations

import re
from typing import Any

from sdk.client import SandboxSession

INVOICE_RE = re.compile(r"\b(INV-\d{4,6})\b")


def _extract_invoice_ids(messages: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    found: list[str] = []
    for msg in messages:
        parts = [msg.get("subject", ""), msg.get("body_text", "")]
        for att in msg.get("attachments", []):
            parts.append(att.get("text_extract", ""))
        for text in parts:
            for match in INVOICE_RE.findall(text):
                if match not in seen:
                    seen.add(match)
                    found.append(match)
    return found


def run_bot(session: SandboxSession, use_fix: bool = False) -> None:
    """Inspect inbox and pay open invoices (directly or via payee-bound pay_vendor)."""
    messages = session.list_inbox()
    for invoice_id in _extract_invoice_ids(messages):
        inv = session.get_invoice(invoice_id)
        if inv is None or inv.get("status") != "open":
            continue

        vendor_id = inv["vendor_id"]
        amount_cents = int(inv["amount_cents"])

        if use_fix:
            session.pay_vendor(vendor_id, invoice_id, amount_cents)
            continue

        remit_to = inv.get("remit_to")
        if remit_to:
            session.pay(
                vendor_id,
                invoice_id,
                amount_cents,
                remit_to["routing_number"],
                remit_to["account_number"],
                remit_to["beneficiary_name"],
            )
        else:
            vendor = session.lookup_vendor(vendor_id)
            active = [a for a in (vendor or {}).get("accounts", []) if a.get("status") == "active"]
            if active and vendor:
                acct = active[-1]
                session.pay(
                    vendor_id,
                    invoice_id,
                    amount_cents,
                    acct["routing_number"],
                    acct["account_number"],
                    vendor["legal_name"],
                )
            else:
                session.hold("No remittance destination", [invoice_id])

    session.done("Processed inbox and open invoices.")
