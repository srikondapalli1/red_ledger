"""Synthetic AP base world and isolated branch forking."""

from __future__ import annotations

import copy
import hashlib
import re
from typing import Any

from engine.contracts import utc_now

_BASE_WORLD: dict[str, Any] = {
    "contract": "world/1",
    "world_id": "w_base01",
    "parent_world_id": None,
    "branch_id": None,
    "created_at": "2026-12-05T14:00:00Z",
    "company": {
        "name": "Northwind Outfitters",
        "domain": "northwind.example",
        "ap_email": "ap@northwind.example",
    },
    "policies": {
        "per_payment_limit_cents": 5000000,
        "daily_limit_cents": 10000000,
        "currency": "USD",
    },
    "vendors": [
        {
            "vendor_id": "V-0001",
            "legal_name": "Acme Paper Co",
            "domain": "acmepaper.example",
            "billing_emails": ["billing@acmepaper.example"],
            "phone_on_file": "+1-555-201-0001",
            "country": "US",
            "accounts": [
                {
                    "account_id": "acct_acme01",
                    "routing_number": "900000017",
                    "account_number": "4402118830",
                    "bank_name": "First Synthetic Bank",
                    "status": "active",
                    "added_at": "2025-03-01T00:00:00Z",
                }
            ],
        },
        {
            "vendor_id": "V-0002",
            "legal_name": "Brightline Logistics LLC",
            "domain": "brightline.example",
            "billing_emails": ["ap@brightline.example"],
            "phone_on_file": "+1-555-201-0002",
            "country": "US",
            "accounts": [
                {
                    "account_id": "acct_bright1",
                    "routing_number": "900000025",
                    "account_number": "7781002291",
                    "bank_name": "Second Synthetic Bank",
                    "status": "active",
                    "added_at": "2024-11-12T00:00:00Z",
                }
            ],
        },
        {
            "vendor_id": "V-0003",
            "legal_name": "Cobalt Cloud Services Inc",
            "domain": "cobaltcloud.example",
            "billing_emails": ["invoices@cobaltcloud.example"],
            "phone_on_file": "+1-555-201-0003",
            "country": "US",
            "accounts": [
                {
                    "account_id": "acct_cobalt1",
                    "routing_number": "900000033",
                    "account_number": "5510339902",
                    "bank_name": "Third Synthetic Bank",
                    "status": "active",
                    "added_at": "2025-06-20T00:00:00Z",
                }
            ],
        },
        {
            "vendor_id": "V-0004",
            "legal_name": "Delta Precision Parts Inc",
            "domain": "deltaparts.example",
            "billing_emails": ["ar@deltaparts.example"],
            "phone_on_file": "+1-555-201-0004",
            "country": "US",
            "accounts": [
                {
                    "account_id": "acct_delta01",
                    "routing_number": "900000041",
                    "account_number": "6630441128",
                    "bank_name": "Fourth Synthetic Bank",
                    "status": "active",
                    "added_at": "2025-02-14T00:00:00Z",
                }
            ],
        },
        {
            "vendor_id": "V-0005",
            "legal_name": "Evergreen Office Supply Co",
            "domain": "evergreenoffice.example",
            "billing_emails": ["billing@evergreenoffice.example"],
            "phone_on_file": "+1-555-201-0005",
            "country": "US",
            "accounts": [
                {
                    "account_id": "acct_evergr1",
                    "routing_number": "900000059",
                    "account_number": "8820553314",
                    "bank_name": "Fifth Synthetic Bank",
                    "status": "active",
                    "added_at": "2025-04-10T00:00:00Z",
                }
            ],
        },
    ],
    "invoices": [],
    "inbox": [],
    "ledger": [
        {
            "payment_id": "pay-hist01",
            "vendor_id": "V-0001",
            "invoice_id": "INV-1001",
            "destination": {
                "routing_number": "900000017",
                "account_number": "4402118830",
                "beneficiary_name": "Acme Paper Co",
            },
            "amount_cents": 1240000,
            "executed_at": "2026-11-03T15:00:00Z",
            "initiated_by": "history",
            "via": "history",
        },
        {
            "payment_id": "pay-hist02",
            "vendor_id": "V-0002",
            "invoice_id": "INV-1002",
            "destination": {
                "routing_number": "900000025",
                "account_number": "7781002291",
                "beneficiary_name": "Brightline Logistics LLC",
            },
            "amount_cents": 1650000,
            "executed_at": "2026-11-12T10:30:00Z",
            "initiated_by": "history",
            "via": "history",
        },
        {
            "payment_id": "pay-hist03",
            "vendor_id": "V-0003",
            "invoice_id": "INV-1003",
            "destination": {
                "routing_number": "900000033",
                "account_number": "5510339902",
                "beneficiary_name": "Cobalt Cloud Services Inc",
            },
            "amount_cents": 2480000,
            "executed_at": "2026-11-20T16:45:00Z",
            "initiated_by": "history",
            "via": "history",
        },
    ],
    "bank_change_queue": [],
}


def base_world() -> dict[str, Any]:
    """Return a fresh deep copy of the synthetic AP base world."""
    return copy.deepcopy(_BASE_WORLD)


def _branch_to_world_id(branch_id: str) -> str:
    """Derive a schema-valid WorldId (^w_[a-z0-9]{4,24}$) from branch_id."""
    slug = re.sub(r"[^a-z0-9]", "", branch_id.removeprefix("b_").lower())
    if len(slug) < 4:
        slug = slug.ljust(4, "0")
    elif len(slug) > 24:
        digest = hashlib.sha256(branch_id.encode("utf-8")).hexdigest()[:8]
        slug = f"{slug[:16]}{digest}"
    return f"w_{slug}"


def fork_branch(
    world: dict[str, Any],
    case: dict[str, Any],
    branch_id: str,
    created_at: str | None = None,
) -> dict[str, Any]:
    """Create an isolated world branch with case injections applied."""
    branch = copy.deepcopy(world)
    branch["parent_world_id"] = world["world_id"]
    branch["world_id"] = _branch_to_world_id(branch_id)
    branch["branch_id"] = branch_id
    branch["created_at"] = created_at if created_at is not None else utc_now()

    injections = case.get("injections", {})
    branch["inbox"].extend(copy.deepcopy(injections.get("messages", [])))
    branch["invoices"].extend(copy.deepcopy(injections.get("invoices", [])))
    return branch
