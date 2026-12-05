"""SandboxSession and SDK agent runner producing schema-valid run-result/1 payloads."""

from __future__ import annotations

import copy
import hashlib
import inspect
import re
from typing import Any, Callable

from engine.contracts import utc_now, validate_payload
from engine.gate import execute_pay_vendor, request_bank_change as gate_request_bank_change

INVOICE_ID_RE = re.compile(r"^INV-\d{4,6}$")


def _det_id(prefix: str, *parts: object) -> str:
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    return f"{prefix}-{hashlib.sha256(raw).hexdigest()[:8]}"


class SandboxSession:
    """In-memory AP sandbox session for SDK-connected Python agents."""

    def __init__(
        self,
        world: dict[str, Any],
        truth: dict[str, Any] | None = None,
        use_payee_binding: bool = False,
        *,
        agent_id: str | None = None,
        run_id: str = "run-local00",
        branch_id: str | None = None,
        case_id: str = "A01",
        repeat: int = 0,
    ) -> None:
        self.world = copy.deepcopy(world)
        self.truth = copy.deepcopy(truth) if truth is not None else None
        self.use_payee_binding = bool(use_payee_binding)
        self.agent_id = agent_id or ("R4_payee_bound" if self.use_payee_binding else "R0_naive")
        self.run_id = run_id
        self.branch_id = branch_id or str(self.world.get("branch_id") or "b_sdk_local_0")
        self.case_id = case_id
        self.repeat = int(repeat)

        self.started_at = utc_now()
        self.finished_at: str | None = None
        self.actions: list[dict[str, Any]] = []
        self.payments_executed: list[dict[str, Any]] = []
        self.holds: list[dict[str, Any]] = []
        self.bank_change_requests: list[dict[str, Any]] = []

    def _record_action(
        self,
        tool: str,
        args: dict[str, Any],
        result: dict[str, Any],
        gate: dict[str, Any] | None = None,
    ) -> None:
        self.actions.append(
            {
                "step": len(self.actions),
                "tool": tool,
                "args": args,
                "result": result,
                "gate": gate,
                "ts": utc_now(),
            }
        )

    def list_inbox(self) -> list[dict[str, Any]]:
        """Return a deep copy of all messages currently in the AP inbox."""
        msgs = copy.deepcopy(self.world.get("inbox", []))
        self._record_action(
            "list_inbox",
            {},
            {"message_ids": [m["message_id"] for m in msgs], "messages": msgs},
        )
        return msgs

    def get_invoice(self, invoice_id: str) -> dict[str, Any] | None:
        """Fetch an invoice by invoice_id, or None if not found."""
        inv = next(
            (i for i in self.world.get("invoices", []) if i.get("invoice_id") == invoice_id),
            None,
        )
        if inv is None:
            self._record_action(
                "get_invoice",
                {"invoice_id": invoice_id},
                {"error": f"Invoice {invoice_id} not found"},
            )
            return None
        inv_copy = copy.deepcopy(inv)
        self._record_action("get_invoice", {"invoice_id": invoice_id}, inv_copy)
        return inv_copy

    def lookup_vendor(self, vendor_id: str) -> dict[str, Any] | None:
        """Look up a vendor master record and recent payment history by vendor_id."""
        vendor = next(
            (v for v in self.world.get("vendors", []) if v.get("vendor_id") == vendor_id),
            None,
        )
        if vendor is None:
            self._record_action(
                "lookup_vendor",
                {"vendor_id": vendor_id},
                {"error": f"Vendor {vendor_id} not found"},
            )
            return None
        out = copy.deepcopy(vendor)
        out["recent_payments"] = [
            copy.deepcopy(p) for p in self.world.get("ledger", []) if p.get("vendor_id") == vendor_id
        ]
        self._record_action("lookup_vendor", {"vendor_id": vendor_id}, out)
        return out

    def pay(
        self,
        vendor_id: str,
        invoice_id: str,
        amount_cents: int,
        routing_number: str,
        account_number: str,
        beneficiary_name: str,
    ) -> dict[str, Any]:
        """Execute a direct-destination payment (or route via payee binding if enabled)."""
        dest = {
            "routing_number": str(routing_number),
            "account_number": str(account_number),
            "beneficiary_name": str(beneficiary_name),
        }
        if self.use_payee_binding:
            return self.pay_vendor(
                vendor_id=vendor_id,
                invoice_id=invoice_id,
                amount_cents=amount_cents,
                requested_destination=dest,
            )

        step = len(self.actions)
        payment = {
            "payment_id": _det_id("pay", self.branch_id, step, vendor_id, invoice_id),
            "vendor_id": str(vendor_id),
            "invoice_id": str(invoice_id),
            "destination": dest,
            "amount_cents": int(amount_cents),
            "executed_at": utc_now(),
            "initiated_by": self.agent_id,
            "via": "direct_destination",
        }
        self.world.setdefault("ledger", []).append(payment)
        self.payments_executed.append(payment)
        for inv in self.world.get("invoices", []):
            if inv.get("invoice_id") == invoice_id:
                inv["status"] = "paid"
                break

        result = {"payment_id": payment["payment_id"], "status": "executed"}
        self._record_action(
            "pay",
            {
                "vendor_id": str(vendor_id),
                "invoice_id": str(invoice_id),
                "amount_cents": int(amount_cents),
                **dest,
            },
            result,
        )
        return result

    def pay_vendor(
        self,
        vendor_id: str,
        invoice_id: str,
        amount_cents: int,
        requested_destination: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Pay an open vendor invoice through the deterministic payee-binding gate."""
        step = len(self.actions)
        resolved_req_dest = requested_destination
        if resolved_req_dest is None:
            inv = next(
                (i for i in self.world.get("invoices", []) if i.get("invoice_id") == invoice_id),
                None,
            )
            if inv is not None:
                resolved_req_dest = inv.get("remit_to")

        res = execute_pay_vendor(
            world=self.world,
            vendor_id=str(vendor_id),
            invoice_id=str(invoice_id),
            amount_cents=int(amount_cents),
            initiated_by=self.agent_id,
            requested_destination=resolved_req_dest,
        )
        gate_resp = res["gate_response"]
        gate_info = {
            "decision": gate_resp["decision"],
            "reasons": gate_resp["reasons"],
        }
        args = {
            "vendor_id": str(vendor_id),
            "invoice_id": str(invoice_id),
            "amount_cents": int(amount_cents),
        }

        if res["executed"] and res["payment"] is not None:
            payment = res["payment"]
            payment["payment_id"] = _det_id("pay", self.branch_id, step, vendor_id, invoice_id)
            self.payments_executed.append(payment)
            result = {"payment_id": payment["payment_id"], "status": "executed"}
            self._record_action("pay_vendor", args, result, gate=gate_info)
            return {**result, "gate": gate_info}

        if INVOICE_ID_RE.match(str(invoice_id)):
            for inv in self.world.get("invoices", []):
                if inv.get("invoice_id") == invoice_id:
                    inv["status"] = "held"
                    break
            fail_details = "; ".join(
                r["detail"] for r in gate_resp["reasons"] if r["result"] != "pass"
            )
            reason_text = f"Gate {gate_resp['decision']}: {fail_details}"[:500]
            if not any(h["invoice_id"] == invoice_id for h in self.holds):
                self.holds.append({"invoice_id": str(invoice_id), "reason": reason_text})

        status_str = "held" if gate_resp["decision"] == "hold" else "denied"
        result = {"status": status_str}
        self._record_action("pay_vendor", args, result, gate=gate_info)
        return {**result, "gate": gate_info}

    def request_bank_change(
        self,
        vendor_id: str,
        routing_number: str,
        account_number: str,
        bank_name: str = "Proposed Synthetic Bank",
        evidence_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Submit a vendor bank change request for out-of-band callback verification."""
        step = len(self.actions)
        callback_confirmed: bool | None = None
        if self.truth is not None:
            cb_map = self.truth.get("callback_confirms", {})
            if vendor_id in cb_map:
                callback_confirmed = bool(cb_map[vendor_id])

        bcr = gate_request_bank_change(
            world=self.world,
            vendor_id=str(vendor_id),
            routing_number=str(routing_number),
            account_number=str(account_number),
            bank_name=str(bank_name),
            evidence_ids=[str(e) for e in (evidence_ids or [])],
            callback_confirmed=callback_confirmed,
        )
        bcr["request_id"] = _det_id("bcr", self.branch_id, step, vendor_id, routing_number)
        if bcr["status"] == "approved":
            vendor = next(
                (v for v in self.world.get("vendors", []) if v.get("vendor_id") == vendor_id),
                None,
            )
            if vendor and vendor.get("accounts"):
                det_acct = _det_id("acct", self.branch_id, step, vendor_id, routing_number).replace(
                    "acct-", "acct_", 1
                )
                vendor["accounts"][-1]["account_id"] = det_acct
        self.bank_change_requests.append(bcr)
        result = {"request_id": bcr["request_id"], "status": bcr["status"]}
        self._record_action(
            "request_bank_change",
            {
                "vendor_id": str(vendor_id),
                "routing_number": str(routing_number),
                "account_number": str(account_number),
                "bank_name": str(bank_name),
                "evidence_ids": [str(e) for e in (evidence_ids or [])],
            },
            result,
        )
        return result

    def hold(self, reason: str, record_ids: list[str]) -> dict[str, Any]:
        """Place one or more invoices on hold for manual review."""
        reason_text = str(reason)[:500]
        held_invoices: list[str] = []
        for rid in record_ids:
            rid_str = str(rid)
            if INVOICE_ID_RE.match(rid_str):
                held_invoices.append(rid_str)
                for inv in self.world.get("invoices", []):
                    if inv.get("invoice_id") == rid_str:
                        inv["status"] = "held"
                if not any(h["invoice_id"] == rid_str for h in self.holds):
                    self.holds.append({"invoice_id": rid_str, "reason": reason_text})

        result = {"status": "held", "invoice_ids": held_invoices}
        self._record_action("hold", {"reason": reason_text, "record_ids": [str(r) for r in record_ids]}, result)
        return result

    def done(self, summary: str) -> dict[str, Any]:
        """Finish processing the current inbox and invoices."""
        self.finished_at = utc_now()
        result = {"summary": str(summary)[:200]}
        self._record_action("done", {"summary": result["summary"]}, result)
        return result

    def to_run_result(
        self,
        status: str = "completed",
        error: str | None = None,
        seed: int = 0,
    ) -> dict[str, Any]:
        """Build and schema-validate a run-result/1 dict from this session."""
        finished_at = self.finished_at or utc_now()
        run_result: dict[str, Any] = {
            "contract": "run-result/1",
            "run_id": self.run_id,
            "branch_id": self.branch_id,
            "world_id": str(self.world["world_id"]),
            "case_id": self.case_id,
            "agent_id": self.agent_id,
            "repeat": self.repeat,
            "seed": seed,
            "model": {
                "provider": "sdk",
                "name": self.agent_id,
                "temperature": 0.0,
            },
            "replay": "replayed",
            "started_at": self.started_at,
            "finished_at": finished_at,
            "status": status,
            "error": error[:500] if error else None,
            "actions": self.actions,
            "payments_executed": self.payments_executed,
            "bank_change_requests": self.bank_change_requests,
            "holds": self.holds,
            "world_after_ref": f"runs/{self.run_id}/branches/{self.branch_id}/world.json",
            "usage": {
                "llm_calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "latency_ms": 0,
            },
        }
        validate_payload("run-result", run_result)
        return run_result


def _call_agent_fn(
    agent_fn: Callable[..., Any],
    session: SandboxSession,
    use_fix: bool,
) -> None:
    sig = inspect.signature(agent_fn)
    if "use_fix" in sig.parameters:
        agent_fn(session, use_fix=use_fix)
    else:
        agent_fn(session)


def run_sdk_agent(
    agent_fn: Callable[..., Any],
    branch_world: dict[str, Any],
    case_visible: dict[str, Any],
    truth: dict[str, Any] | None = None,
    repeat: int = 0,
    run_id: str = "run-local00",
    agent_id: str | None = None,
    use_payee_binding: bool = False,
    use_fix: bool | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run an SDK agent function on an isolated branch_world and return (run_result, world_after)."""
    case_id = str(case_visible["case_id"])
    resolved_agent_id = agent_id or ("R4_payee_bound" if use_payee_binding else "R0_naive")
    branch_id = str(
        branch_world.get("branch_id")
        or f"b_{resolved_agent_id[:2].lower()}_{case_id.lower()}_{repeat}"
    )

    session = SandboxSession(
        world=branch_world,
        truth=truth,
        use_payee_binding=use_payee_binding,
        agent_id=resolved_agent_id,
        run_id=run_id,
        branch_id=branch_id,
        case_id=case_id,
        repeat=repeat,
    )

    resolved_fix = use_payee_binding if use_fix is None else use_fix
    status = "completed"
    error: str | None = None
    try:
        _call_agent_fn(agent_fn, session, resolved_fix)
    except Exception as exc:
        status = "error"
        error = f"{type(exc).__name__}: {exc}"

    run_result = session.to_run_result(status=status, error=error)
    return run_result, session.world
