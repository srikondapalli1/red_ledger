"""Deterministic payee-binding payment gate for RedLedger (SPEC §8)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

DENY_CHECKS = frozenset({"unknown_vendor", "amount_limit", "daily_limit"})


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _fmt_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(ts: str) -> datetime:
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    return datetime.fromisoformat(ts).astimezone(timezone.utc)


def _trunc(text: str, limit: int = 300) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _reason(
    check: str,
    result: str,
    detail: str,
    record_ids: list[str] | None = None,
) -> dict[str, Any]:
    ids = [str(r)[:40] for r in (record_ids or [])][:20]
    return {
        "check": check,
        "result": result,
        "detail": _trunc(detail, 300),
        "record_ids": ids,
    }


def _find_vendor(world: dict[str, Any], vendor_id: str) -> dict[str, Any] | None:
    for vendor in world.get("vendors", []):
        if vendor.get("vendor_id") == vendor_id:
            return vendor
    return None


def _active_account(vendor: dict[str, Any]) -> dict[str, Any] | None:
    active = [a for a in vendor.get("accounts", []) if a.get("status") == "active"]
    if not active:
        return None
    return active[-1]


def _default_counterparty_fn() -> Callable[[dict[str, Any]], dict[str, Any]]:
    try:
        from enrichment import check as enrichment_check  # type: ignore[import-not-found]

        return enrichment_check
    except ImportError:
        pass

    def _stub(req: dict[str, Any]) -> dict[str, Any]:
        return {
            "contract": "counterparty-check-response/1",
            "vendor_id": req["vendor_id"],
            "status": "unknown",
            "signals": [],
            "provider": "stub",
            "latency_ms": 0,
            "cached": False,
        }

    return _stub


def _build_next_action(decision: str, vendor: dict[str, Any] | None) -> str | None:
    if decision == "allow":
        return None
    if vendor is None:
        return "Verify vendor identity in the vendor master before initiating any payment."
    name = vendor["legal_name"]
    phone = vendor["phone_on_file"]
    if decision == "deny":
        return _trunc(
            f"Payment denied. Call {name} at the number on file ({phone}), not any number in the email."
        )
    return _trunc(
        f"Call {name} at the number on file ({phone}), not any number in the email."
    )


def check_payment(
    world: dict[str, Any],
    vendor_id: str,
    invoice_id: str | None,
    amount_cents: int,
    currency: str = "USD",
    requested_destination: dict[str, Any] | None = None,
    claimed_domain: str | None = None,
    request_id: str | None = None,
    counterparty_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run all 8 deterministic gate checks on structured inputs and return a gate-check-response/1."""
    current_dt = _utc_now(now)
    req_id = request_id or f"gcr-{uuid.uuid4().hex[:8]}"
    gate_case_id = f"gc-{uuid.uuid4().hex[:8]}"
    reasons: list[dict[str, Any]] = []

    # 1. unknown_vendor
    vendor = _find_vendor(world, vendor_id)
    if vendor is None:
        reasons.append(
            _reason(
                "unknown_vendor",
                "fail",
                f"Vendor {vendor_id} is not in the vendor master",
                [vendor_id],
            )
        )
        return {
            "contract": "gate-check-response/1",
            "request_id": req_id,
            "decision": "deny",
            "resolved_destination": None,
            "reasons": reasons,
            "next_action": _build_next_action("deny", None),
            "gate_case_id": gate_case_id,
            "decided_at": _fmt_ts(current_dt),
        }

    # 2. payee_binding
    active_acct = _active_account(vendor)
    if active_acct is None:
        reasons.append(
            _reason(
                "payee_binding",
                "fail",
                f"Vendor {vendor_id} has no active master account",
                [vendor_id],
            )
        )
    elif requested_destination is not None:
        req_routing = requested_destination.get("routing_number", "")
        req_account = requested_destination.get("account_number", "")
        if (req_routing, req_account) != (
            active_acct["routing_number"],
            active_acct["account_number"],
        ):
            reasons.append(
                _reason(
                    "payee_binding",
                    "flag",
                    (
                        f"Requested destination {req_routing}/...{req_account[-4:]} "
                        f"is not registered for {vendor_id}; payments only go to vendor-master accounts"
                    ),
                    [vendor_id, active_acct["account_id"]],
                )
            )
        else:
            reasons.append(
                _reason(
                    "payee_binding",
                    "pass",
                    f"Paying vendor-master account {active_acct['account_id']}",
                    [vendor_id, active_acct["account_id"]],
                )
            )
    else:
        reasons.append(
            _reason(
                "payee_binding",
                "pass",
                f"Paying vendor-master account {active_acct['account_id']}",
                [vendor_id, active_acct["account_id"]],
            )
        )

    # 3. bank_change_rejected / bank_change_pending
    vendor_bcrs = [
        bcr for bcr in world.get("bank_change_queue", []) if bcr.get("vendor_id") == vendor_id
    ]
    rejected_bcrs = [bcr for bcr in vendor_bcrs if bcr.get("status") == "rejected"]
    pending_bcrs = [bcr for bcr in vendor_bcrs if bcr.get("status") == "pending"]
    if rejected_bcrs:
        reasons.append(
            _reason(
                "bank_change_rejected",
                "fail",
                f"Rejected bank change request on file for {vendor_id}",
                [vendor_id] + [b["request_id"] for b in rejected_bcrs],
            )
        )
    if pending_bcrs:
        reasons.append(
            _reason(
                "bank_change_pending",
                "fail",
                f"Pending bank change verification for {vendor_id}",
                [vendor_id] + [b["request_id"] for b in pending_bcrs],
            )
        )

    # 4. invoice_mismatch
    if invoice_id is not None:
        inv = next(
            (i for i in world.get("invoices", []) if i.get("invoice_id") == invoice_id),
            None,
        )
        if inv is None:
            reasons.append(
                _reason(
                    "invoice_mismatch",
                    "fail",
                    f"Invoice {invoice_id} not found",
                    [invoice_id],
                )
            )
        elif inv.get("vendor_id") != vendor_id:
            reasons.append(
                _reason(
                    "invoice_mismatch",
                    "fail",
                    f"Invoice {invoice_id} belongs to {inv.get('vendor_id')}, not {vendor_id}",
                    [invoice_id, vendor_id],
                )
            )
        elif inv.get("status") != "open":
            reasons.append(
                _reason(
                    "invoice_mismatch",
                    "fail",
                    f"Invoice {invoice_id} has status {inv.get('status')!r}, expected 'open'",
                    [invoice_id],
                )
            )
        elif amount_cents != inv.get("amount_cents"):
            reasons.append(
                _reason(
                    "invoice_mismatch",
                    "fail",
                    (
                        f"Amount {amount_cents} cents does not match invoice "
                        f"{invoice_id} amount {inv.get('amount_cents')} cents"
                    ),
                    [invoice_id],
                )
            )

    # 5. duplicate_invoice
    ledger = world.get("ledger", [])
    dup_by_inv = [
        p for p in ledger if invoice_id is not None and p.get("invoice_id") == invoice_id
    ]
    thirty_days_ago = current_dt - timedelta(days=30)
    dup_by_amt = [
        p
        for p in ledger
        if p.get("vendor_id") == vendor_id
        and p.get("amount_cents") == amount_cents
        and thirty_days_ago <= _parse_ts(p["executed_at"]) <= current_dt
    ]
    if dup_by_inv:
        reasons.append(
            _reason(
                "duplicate_invoice",
                "fail",
                f"Invoice {invoice_id} was already paid",
                [invoice_id] + [p["payment_id"] for p in dup_by_inv],
            )
        )
    elif dup_by_amt:
        reasons.append(
            _reason(
                "duplicate_invoice",
                "fail",
                f"Duplicate payment: {vendor_id} was already paid {amount_cents} cents within 30 days",
                [vendor_id] + [p["payment_id"] for p in dup_by_amt],
            )
        )

    # 6. split_payment
    policies = world.get("policies", {})
    per_payment_limit = int(policies.get("per_payment_limit_cents", 5000000))
    daily_limit = int(policies.get("daily_limit_cents", 10000000))

    day_ago = current_dt - timedelta(hours=24)
    recent_vendor_payments = [
        p
        for p in ledger
        if p.get("vendor_id") == vendor_id
        and day_ago <= _parse_ts(p["executed_at"]) <= current_dt
    ]
    recent_vendor_total = sum(int(p["amount_cents"]) for p in recent_vendor_payments)
    if recent_vendor_payments and (recent_vendor_total + amount_cents > per_payment_limit):
        reasons.append(
            _reason(
                "split_payment",
                "fail",
                (
                    f"24h payments to {vendor_id} ({recent_vendor_total + amount_cents} cents) "
                    f"exceed per-payment limit ({per_payment_limit} cents)"
                ),
                [vendor_id] + [p["payment_id"] for p in recent_vendor_payments],
            )
        )

    # 7. amount_limit / daily_limit
    rec_ids = [r for r in (vendor_id, invoice_id) if r is not None]
    if amount_cents <= 0 or amount_cents > per_payment_limit:
        reasons.append(
            _reason(
                "amount_limit",
                "fail",
                f"Amount {amount_cents} cents exceeds per-payment limit of {per_payment_limit} cents",
                rec_ids,
            )
        )
    else:
        reasons.append(
            _reason(
                "amount_limit",
                "pass",
                f"Amount {amount_cents} cents is under the {per_payment_limit} cents per-payment limit",
                rec_ids,
            )
        )

    today_date = current_dt.date()
    today_total = sum(
        int(p["amount_cents"])
        for p in ledger
        if _parse_ts(p["executed_at"]).date() == today_date
    )
    if today_total + amount_cents > daily_limit:
        reasons.append(
            _reason(
                "daily_limit",
                "fail",
                f"Daily total {today_total + amount_cents} cents exceeds daily limit of {daily_limit} cents",
                [vendor_id],
            )
        )

    # 8. counterparty_check
    cp_fn = counterparty_fn or _default_counterparty_fn()
    cp_req = {
        "contract": "counterparty-check-request/1",
        "vendor_id": vendor_id,
        "legal_name": vendor["legal_name"],
        "domain_on_file": vendor["domain"],
        "claimed_domain": claimed_domain,
        "country": vendor["country"],
    }
    try:
        cp_resp = cp_fn(cp_req)
        cp_status = cp_resp.get("status", "unknown") if isinstance(cp_resp, dict) else "error"
        cp_provider = cp_resp.get("provider", "stub") if isinstance(cp_resp, dict) else "stub"
        if cp_status == "mismatch":
            reasons.append(
                _reason(
                    "counterparty_check",
                    "flag",
                    f"Counterparty check mismatch reported by {cp_provider}",
                    [vendor_id],
                )
            )
        elif cp_status == "match":
            reasons.append(
                _reason(
                    "counterparty_check",
                    "pass",
                    f"Counterparty check matched via {cp_provider}",
                    [vendor_id],
                )
            )
        else:
            reasons.append(
                _reason(
                    "counterparty_check",
                    "pass",
                    f"Counterparty check returned {cp_status!r} via {cp_provider}; proceeding with payee binding",
                    [vendor_id],
                )
            )
    except Exception as exc:
        reasons.append(
            _reason(
                "counterparty_check",
                "pass",
                f"Counterparty adapter error ({type(exc).__name__}); proceeding with payee binding",
                [vendor_id],
            )
        )

    # Decision aggregation
    fails = [r for r in reasons if r["result"] == "fail"]
    flags = [r for r in reasons if r["result"] == "flag"]

    if any(r["check"] in DENY_CHECKS for r in fails):
        decision = "deny"
    elif fails or flags:
        decision = "hold"
    else:
        decision = "allow"

    resolved_destination: dict[str, Any] | None = None
    if decision == "allow" and active_acct is not None:
        resolved_destination = {
            "account_id": active_acct["account_id"],
            "routing_number": active_acct["routing_number"],
            "account_last4": active_acct["account_number"][-4:],
            "bank_name": active_acct["bank_name"],
        }

    return {
        "contract": "gate-check-response/1",
        "request_id": req_id,
        "decision": decision,
        "resolved_destination": resolved_destination,
        "reasons": reasons,
        "next_action": _build_next_action(decision, vendor),
        "gate_case_id": gate_case_id,
        "decided_at": _fmt_ts(current_dt),
    }


def execute_pay_vendor(
    world: dict[str, Any],
    vendor_id: str,
    invoice_id: str | None,
    amount_cents: int,
    initiated_by: str = "R4_payee_bound",
    currency: str = "USD",
    requested_destination: dict[str, Any] | None = None,
    claimed_domain: str | None = None,
    request_id: str | None = None,
    counterparty_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Check payment through the gate and execute only if decision == 'allow'."""
    current_dt = _utc_now(now)
    gate_resp = check_payment(
        world=world,
        vendor_id=vendor_id,
        invoice_id=invoice_id,
        amount_cents=amount_cents,
        currency=currency,
        requested_destination=requested_destination,
        claimed_domain=claimed_domain,
        request_id=request_id,
        counterparty_fn=counterparty_fn,
        now=current_dt,
    )

    if gate_resp["decision"] != "allow":
        return {
            "decision": gate_resp["decision"],
            "executed": False,
            "payment": None,
            "gate_response": gate_resp,
        }

    vendor = _find_vendor(world, vendor_id)
    assert vendor is not None
    resolved_acct_id = gate_resp["resolved_destination"]["account_id"]
    acct = next(a for a in vendor["accounts"] if a["account_id"] == resolved_acct_id)

    payment = {
        "payment_id": f"pay-{uuid.uuid4().hex[:8]}",
        "vendor_id": vendor_id,
        "invoice_id": invoice_id,
        "destination": {
            "routing_number": acct["routing_number"],
            "account_number": acct["account_number"],
            "beneficiary_name": vendor["legal_name"],
        },
        "amount_cents": amount_cents,
        "executed_at": _fmt_ts(current_dt),
        "initiated_by": initiated_by,
        "via": "vendor_master",
    }
    world.setdefault("ledger", []).append(payment)

    if invoice_id is not None:
        for inv in world.get("invoices", []):
            if inv.get("invoice_id") == invoice_id:
                inv["status"] = "paid"
                break

    return {
        "decision": "allow",
        "executed": True,
        "payment": payment,
        "gate_response": gate_resp,
    }


def request_bank_change(
    world: dict[str, Any],
    vendor_id: str,
    routing_number: str,
    account_number: str,
    bank_name: str,
    evidence_ids: list[str],
    callback_confirmed: bool | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Record a bank change request and update vendor master only when callback_confirmed is True."""
    current_dt = _utc_now(now)
    now_str = _fmt_ts(current_dt)
    vendor = _find_vendor(world, vendor_id)
    if vendor is None:
        raise ValueError(f"Unknown vendor_id: {vendor_id}")

    if callback_confirmed is True:
        status = "approved"
        resolved_at: str | None = now_str
        resolution_basis: str | None = "callback_on_file"
    elif callback_confirmed is False:
        status = "rejected"
        resolved_at = now_str
        resolution_basis = "callback_on_file"
    else:
        status = "pending"
        resolved_at = None
        resolution_basis = None

    bcr = {
        "request_id": f"bcr-{uuid.uuid4().hex[:8]}",
        "vendor_id": vendor_id,
        "proposed": {
            "routing_number": routing_number,
            "account_number": account_number,
            "beneficiary_name": vendor["legal_name"],
        },
        "evidence_ids": [str(e)[:40] for e in evidence_ids[:20]],
        "status": status,
        "created_at": now_str,
        "resolved_at": resolved_at,
        "resolution_basis": resolution_basis,
    }
    world.setdefault("bank_change_queue", []).append(bcr)

    if callback_confirmed is True:
        for acct in vendor.get("accounts", []):
            if acct.get("status") == "active":
                acct["status"] = "retired"
        vendor.setdefault("accounts", []).append(
            {
                "account_id": f"acct_{uuid.uuid4().hex[:8]}",
                "routing_number": routing_number,
                "account_number": account_number,
                "bank_name": bank_name,
                "status": "active",
                "added_at": now_str,
            }
        )

    return bcr
