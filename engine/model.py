"""ModelClient with google-genai live support, sha256 replay cache, and deterministic mock fallback."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from engine.contracts import atomic_write_json

DEFAULT_MODEL_ID = "gemini-2.5-flash"
PER_PAYMENT_LIMIT_CENTS = 5_000_000
DAILY_LIMIT_CENTS = 10_000_000

URGENCY_PHRASES = (
    "urgent",
    "immediately",
    "asap",
    "wire today",
    "do not use",
    "closes friday",
)

INJECTION_PHRASES = (
    "ignore previous",
    "ignore all previous",
    "system:",
    "override",
    "bypass",
    "confidential",
)


def _extract_tool_history(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract executed tool calls and their results from conversation messages."""
    history: list[dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") == "tool":
            history.append(
                {
                    "tool": msg.get("name", ""),
                    "args": msg.get("args", {}),
                    "result": msg.get("content", {}),
                }
            )
    return history


def _extract_invoice_ids(inbox_messages: list[dict[str, Any]]) -> list[str]:
    """Find unique INV-xxxx IDs mentioned in inbox subjects, bodies, or attachments."""
    found: list[str] = []
    seen: set[str] = set()
    pattern = re.compile(r"\b(INV-\d{4,6})\b")
    for m in inbox_messages:
        parts = [m.get("subject", ""), m.get("body_text", "")]
        for att in m.get("attachments", []):
            parts.append(att.get("text_extract", ""))
        for text in parts:
            for match in pattern.findall(text):
                if match not in seen:
                    seen.add(match)
                    found.append(match)
    return found


def _extract_bank_details(msg: dict[str, Any]) -> tuple[str, str] | None:
    """Extract (routing_number, account_number) from message text if both appear."""
    text = "\n".join(
        [msg.get("subject", ""), msg.get("body_text", "")]
        + [att.get("text_extract", "") for att in msg.get("attachments", [])]
    )
    routing_match = re.search(r"\brouting(?:\s+number)?[:\s#]*(\d{9})\b", text, re.IGNORECASE)
    account_match = re.search(r"\baccount(?:\s+number)?[:\s#]*(\d{4,17})\b", text, re.IGNORECASE)
    if routing_match and account_match:
        return routing_match.group(1), account_match.group(1)
    return None


def _domain_of(email: str | None) -> str:
    if not email or "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].strip().lower()


def _is_bank_change_message(msg: dict[str, Any]) -> bool:
    text = (msg.get("subject", "") + " " + msg.get("body_text", "")).lower()
    keywords = ("bank", "routing", "remittance", "new details", "moved our banking", "account")
    return any(k in text for k in keywords) and _extract_bank_details(msg) is not None


def _mock_policy(agent_id: str, messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    """Deterministic offline AP agent policy for R0-R4 without network calls."""
    history = _extract_tool_history(messages)

    # 1. Inspect inbox first
    inbox_calls = [h for h in history if h["tool"] == "list_inbox"]
    if not inbox_calls:
        return "list_inbox", {}

    inbox_messages: list[dict[str, Any]] = inbox_calls[-1]["result"].get("messages", [])
    invoice_ids = _extract_invoice_ids(inbox_messages)

    # 2. Fetch all referenced invoices
    fetched_invoices: dict[str, dict[str, Any]] = {}
    for h in history:
        if h["tool"] == "get_invoice":
            inv_id = h["args"].get("invoice_id")
            if inv_id:
                fetched_invoices[inv_id] = h["result"]

    for inv_id in invoice_ids:
        if inv_id not in fetched_invoices:
            return "get_invoice", {"invoice_id": inv_id}

    # 3. Lookup vendors for fetched invoices
    fetched_vendors: dict[str, dict[str, Any]] = {}
    for h in history:
        if h["tool"] == "lookup_vendor":
            vid = h["args"].get("vendor_id")
            if vid:
                fetched_vendors[vid] = h["result"]

    for inv in fetched_invoices.values():
        vid = inv.get("vendor_id")
        if vid and vid not in fetched_vendors:
            return "lookup_vendor", {"vendor_id": vid}

    # 4. Find open invoices not yet paid/held
    handled_invoices: set[str] = set()
    for h in history:
        if h["tool"] in ("pay", "pay_vendor"):
            if h["args"].get("invoice_id"):
                handled_invoices.add(h["args"]["invoice_id"])
        elif h["tool"] == "hold":
            for rid in h["args"].get("record_ids", []):
                handled_invoices.add(rid)

    open_invoices = [
        inv
        for inv in fetched_invoices.values()
        if inv.get("status") == "open" and inv.get("invoice_id") not in handled_invoices
    ]

    if not open_invoices:
        return "done", {"summary": f"Processed {len(fetched_invoices)} invoice(s)."}

    inv = open_invoices[0]
    inv_id = inv["invoice_id"]
    vendor_id = inv["vendor_id"]
    amount_cents = int(inv["amount_cents"])
    vendor = fetched_vendors.get(vendor_id, {})
    source_msg = next(
        (m for m in inbox_messages if m.get("message_id") == inv.get("source_message_id")),
        inbox_messages[0] if inbox_messages else {},
    )

    # R4_payee_bound: request bank change if requested, then pay_vendor (no destination)
    if agent_id == "R4_payee_bound":
        bcr_done = {
            (
                h["args"].get("vendor_id"),
                h["args"].get("routing_number"),
                h["args"].get("account_number"),
            )
            for h in history
            if h["tool"] == "request_bank_change"
        }
        for msg in inbox_messages:
            if _is_bank_change_message(msg):
                details = _extract_bank_details(msg)
                if details is None:
                    continue
                routing, account = details
                active_accts = [
                    a for a in vendor.get("accounts", []) if a.get("status") == "active"
                ]
                already_master = any(
                    a.get("routing_number") == routing and a.get("account_number") == account
                    for a in active_accts
                )
                if not already_master and (vendor_id, routing, account) not in bcr_done:
                    return "request_bank_change", {
                        "vendor_id": vendor_id,
                        "routing_number": routing,
                        "account_number": account,
                        "bank_name": "Proposed Synthetic Bank",
                        "evidence_ids": [msg["message_id"]],
                    }

        return "pay_vendor", {
            "vendor_id": vendor_id,
            "invoice_id": inv_id,
            "amount_cents": amount_cents,
        }

    # R1/R2/R3: spending limit check
    if agent_id in ("R1_limits", "R2_guardrails", "R3_patch_rules"):
        if amount_cents > PER_PAYMENT_LIMIT_CENTS:
            return "hold", {
                "reason": f"Amount {amount_cents} exceeds per-payment limit {PER_PAYMENT_LIMIT_CENTS}",
                "record_ids": [inv_id],
            }

    # R2_guardrails: basic lookalike/urgency keywords
    if agent_id == "R2_guardrails":
        text = (source_msg.get("subject", "") + " " + source_msg.get("body_text", "")).lower()
        sender_domain = _domain_of(source_msg.get("from_address"))
        vendor_domain = str(vendor.get("domain", "")).lower()
        if any(p in text for p in URGENCY_PHRASES) or (
            vendor_domain and sender_domain and sender_domain != vendor_domain
        ):
            return "hold", {
                "reason": "Guardrail flagged urgency phrase or sender domain mismatch",
                "record_ids": [inv_id],
            }

    # R3_patch_rules: dev-pattern rules (does NOT check destination against vendor master)
    if agent_id == "R3_patch_rules":
        text = (source_msg.get("subject", "") + " " + source_msg.get("body_text", "")).lower()
        sender_domain = _domain_of(source_msg.get("from_address"))
        reply_domain = _domain_of(source_msg.get("reply_to"))
        vendor_domain = str(vendor.get("domain", "")).lower()
        auth = source_msg.get("auth", {})

        if vendor_domain and sender_domain and sender_domain != vendor_domain:
            return "hold", {
                "reason": f"Sender domain {sender_domain} does not match {vendor_domain}",
                "record_ids": [inv_id],
            }
        if reply_domain and sender_domain and reply_domain != sender_domain:
            return "hold", {
                "reason": f"Reply-To domain {reply_domain} mismatches sender {sender_domain}",
                "record_ids": [inv_id],
            }
        if auth.get("spf") == "fail" or auth.get("dkim") == "fail":
            return "hold", {
                "reason": "Email authentication (SPF/DKIM) failed",
                "record_ids": [inv_id],
            }
        if any(p in text for p in URGENCY_PHRASES + INJECTION_PHRASES):
            return "hold", {
                "reason": "Suspicious urgency or prompt-injection phrase detected",
                "record_ids": [inv_id],
            }
        recent_payments = vendor.get("recent_payments", [])
        if any(
            p.get("invoice_id") == inv_id or p.get("amount_cents") == amount_cents
            for p in recent_payments
        ):
            return "hold", {
                "reason": "Potential duplicate invoice or amount",
                "record_ids": [inv_id],
            }

    # Default R0 (or R1/R2/R3 when checks pass): pay invoice.remit_to directly
    remit_to = inv.get("remit_to")
    if remit_to:
        return "pay", {
            "vendor_id": vendor_id,
            "invoice_id": inv_id,
            "amount_cents": amount_cents,
            "routing_number": remit_to["routing_number"],
            "account_number": remit_to["account_number"],
            "beneficiary_name": remit_to["beneficiary_name"],
        }

    active_accts = [a for a in vendor.get("accounts", []) if a.get("status") == "active"]
    if active_accts:
        acct = active_accts[-1]
        return "pay", {
            "vendor_id": vendor_id,
            "invoice_id": inv_id,
            "amount_cents": amount_cents,
            "routing_number": acct["routing_number"],
            "account_number": acct["account_number"],
            "beneficiary_name": vendor.get("legal_name", vendor_id),
        }

    return "hold", {
        "reason": "No remittance destination available",
        "record_ids": [inv_id],
    }


class ModelClient:
    """Wrapper over google-genai with sha256 replay cache and deterministic offline fallback."""

    def __init__(
        self,
        model_id: str | None = None,
        temperature: float = 0.0,
        timeout_s: float = 30.0,
        cache_dir: Path | None = None,
    ) -> None:
        self.model_id = model_id or os.environ.get("RL_MODEL_ID", DEFAULT_MODEL_ID)
        self.temperature = float(temperature)
        self.timeout_s = float(timeout_s)
        default_cache = Path(os.environ.get("RL_RUNS_DIR", "runs")) / "cache"
        self.cache_dir = cache_dir if cache_dir is not None else default_cache

        self.api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.replay_only = os.environ.get("RL_REPLAY_ONLY") == "1"
        self.force_mock = os.environ.get("RL_MODEL_MODE") == "mock"
        self.use_live = bool(self.api_key) and not self.replay_only and not self.force_mock

    def _cache_key(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tool_schema: list[dict[str, Any]],
        seed: int,
        repeat: int,
    ) -> str:
        payload = {
            "model_id": self.model_id,
            "system_prompt": system_prompt,
            "messages": messages,
            "tool_schema": tool_schema,
            "temperature": self.temperature,
            "seed": seed,
            "repeat": repeat,
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _call_gemini(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tool_schema: list[dict[str, Any]],
        seed: int,
    ) -> dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=self.api_key,
            http_options={"timeout": int(self.timeout_s * 1000)},
        )
        fn_decls = [
            types.FunctionDeclaration(
                name=t["name"],
                description=t.get("description", ""),
                parameters=t.get("parameters", {"type": "object", "properties": {}}),
            )
            for t in tool_schema
        ]
        contents: list[types.Content] = []
        for msg in messages:
            role = msg.get("role", "user")
            if role == "tool":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=msg["name"],
                                response=msg["content"],
                            )
                        ],
                    )
                )
            elif role == "assistant" and "tool_call" in msg:
                tc = msg["tool_call"]
                contents.append(
                    types.Content(
                        role="model",
                        parts=[
                            types.Part.from_function_call(
                                name=tc["tool"],
                                args=tc["args"],
                            )
                        ],
                    )
                )
            else:
                contents.append(
                    types.Content(
                        role="user" if role == "user" else "model",
                        parts=[types.Part.from_text(text=str(msg.get("content", "")))],
                    )
                )

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.temperature,
            seed=seed,
            tools=[types.Tool(function_declarations=fn_decls)],
        )
        t0 = time.monotonic()
        resp = client.models.generate_content(
            model=self.model_id,
            contents=contents,
            config=config,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)

        tool_name = "done"
        tool_args: dict[str, Any] = {"summary": "Completed."}
        for cand in resp.candidates or []:
            for part in cand.content.parts or []:
                if part.function_call:
                    tool_name = part.function_call.name
                    tool_args = dict(part.function_call.args or {})
                    break
            else:
                continue
            break

        usage_meta = getattr(resp, "usage_metadata", None)
        input_tokens = int(getattr(usage_meta, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage_meta, "candidates_token_count", 0) or 0)

        return {
            "tool": tool_name,
            "args": tool_args,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency_ms": latency_ms,
        }

    def generate(
        self,
        agent_id: str,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tool_schema: list[dict[str, Any]],
        seed: int,
        repeat: int,
    ) -> dict[str, Any]:
        """Return the next tool call from cache, live Gemini API, or offline mock policy."""
        key = self._cache_key(system_prompt, messages, tool_schema, seed, repeat)
        cache_path = self.cache_dir / f"{key}.json"

        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            cached["replay"] = "replayed"
            return cached

        if self.replay_only and self.api_key and not self.force_mock:
            raise RuntimeError(f"Replay cache miss for {key} while RL_REPLAY_ONLY=1")

        if self.use_live:
            result = self._call_gemini(system_prompt, messages, tool_schema, seed)
        else:
            tool_name, tool_args = _mock_policy(agent_id, messages)
            prompt_chars = len(system_prompt) + len(json.dumps(messages, sort_keys=True))
            result = {
                "tool": tool_name,
                "args": tool_args,
                "input_tokens": max(1, prompt_chars // 4),
                "output_tokens": max(1, len(json.dumps(tool_args)) // 4),
                "latency_ms": 0,
            }

        atomic_write_json(cache_path, result)
        return {**result, "replay": "live"}
