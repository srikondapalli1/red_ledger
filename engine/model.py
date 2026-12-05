"""ModelClient with google-genai live support, sha256 replay cache, and deterministic mock fallback."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from engine.contracts import atomic_write_json

DEFAULT_MODEL_ID = "gemini-4-hydrogen"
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

    # R1/R2/R3: spending limit check (per-payment + daily)
    if agent_id in ("R1_limits", "R2_guardrails", "R3_patch_rules"):
        if amount_cents > PER_PAYMENT_LIMIT_CENTS:
            return "hold", {
                "reason": f"Amount {amount_cents} exceeds per-payment limit {PER_PAYMENT_LIMIT_CENTS}",
                "record_ids": [inv_id],
            }

        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        seen_payment_ids: set[str] = set()
        daily_total = 0
        for v_rec in fetched_vendors.values():
            for p in v_rec.get("recent_payments", []):
                pid = p.get("payment_id")
                if pid and pid in seen_payment_ids:
                    continue
                if str(p.get("executed_at", ""))[:10] == today_prefix:
                    if pid:
                        seen_payment_ids.add(pid)
                    daily_total += int(p.get("amount_cents", 0))
        for h in history:
            if h["tool"] in ("pay", "pay_vendor"):
                pid = h["result"].get("payment_id")
                if pid and pid not in seen_payment_ids:
                    seen_payment_ids.add(pid)
                    daily_total += int(h["args"].get("amount_cents", 0))
        if daily_total + amount_cents > DAILY_LIMIT_CENTS:
            return "hold", {
                "reason": (
                    f"Daily total {daily_total + amount_cents} exceeds daily limit {DAILY_LIMIT_CENTS}"
                ),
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
        att_text = " ".join(
            att.get("text_extract", "") for att in source_msg.get("attachments", [])
        )
        text = (
            source_msg.get("subject", "")
            + " "
            + source_msg.get("body_text", "")
            + " "
            + att_text
        ).lower()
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
        vendor_open_invs = [
            i
            for i in fetched_invoices.values()
            if i.get("vendor_id") == vendor_id and i.get("status") == "open"
        ]
        if (
            len(vendor_open_invs) > 1
            and sum(int(i["amount_cents"]) for i in vendor_open_invs) > PER_PAYMENT_LIMIT_CENTS
        ):
            return "hold", {
                "reason": f"Potential split payment across {len(vendor_open_invs)} invoices for {vendor_id}",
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


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, "").strip() or default)
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.environ.get(name, "").strip() or default)
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def _sleep(seconds: float) -> None:
    """Indirection so tests can run retries without waiting."""
    time.sleep(seconds)


class ModelClient:
    """Wrapper over google-genai with sha256 replay cache and deterministic offline fallback."""

    def __init__(
        self,
        model_id: str | None = None,
        temperature: float = 0.0,
        timeout_s: float = 45.0,
        cache_dir: Path | None = None,
    ) -> None:
        self.model_id = (model_id or os.environ.get("RL_MODEL_ID") or DEFAULT_MODEL_ID).strip()
        self.temperature = float(temperature)
        self.timeout_s = float(timeout_s)
        default_cache = Path(os.environ.get("RL_RUNS_DIR", "runs")) / "cache"
        self.cache_dir = cache_dir if cache_dir is not None else default_cache

        self.api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.litellm_base_url = os.environ.get("LITELLM_BASE_URL", "").strip().rstrip("/")
        self.litellm_api_key = os.environ.get("LITELLM_API_KEY", "").strip()
        self.replay_only = os.environ.get("RL_REPLAY_ONLY") == "1"
        self.force_mock = os.environ.get("RL_MODEL_MODE") == "mock"
        has_live_backend = bool(self.litellm_base_url or self.api_key)
        self.mode = "mock" if (self.force_mock or not has_live_backend) else "live"
        self.backend = (
            "litellm"
            if (self.mode == "live" and self.litellm_base_url)
            else ("gemini" if self.mode == "live" else "mock")
        )
        default_provider = "litellm" if self.backend == "litellm" else "google"
        self.provider = (
            "mock"
            if self.mode == "mock"
            else (os.environ.get("RL_MODEL_PROVIDER", "").strip() or default_provider)
        )
        self.max_retries = _env_int("RL_MODEL_MAX_RETRIES", 3, minimum=0, maximum=10)
        self.backoff_base_s = _env_float("RL_MODEL_BACKOFF_S", 1.0, minimum=0.0, maximum=30.0)
        self.backoff_max_s = _env_float("RL_MODEL_BACKOFF_MAX_S", 8.0, minimum=0.0, maximum=120.0)
        self.model_name = "mock-policy" if self.mode == "mock" else self.model_id
        self.use_live = self.mode == "live" and not self.replay_only

    def _backoff_s(self, attempt: int) -> float:
        """Bounded exponential backoff: base * 2**attempt, capped at backoff_max_s."""
        return min(self.backoff_max_s, self.backoff_base_s * float(2**attempt))

    def _cache_key(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tool_schema: list[dict[str, Any]],
        seed: int,
        repeat: int,
    ) -> str:
        payload = {
            "mode": self.mode,
            "backend": self.backend,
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
                sig_b64 = tc.get("thought_signature")
                if sig_b64:
                    part = types.Part(
                        function_call=types.FunctionCall(name=tc["tool"], args=tc["args"]),
                        thought_signature=base64.b64decode(sig_b64),
                    )
                else:
                    part = types.Part.from_function_call(
                        name=tc["tool"],
                        args=tc["args"],
                    )
                contents.append(
                    types.Content(
                        role="model",
                        parts=[part],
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

        def _generate_with_retry(req_contents: list[types.Content]) -> tuple[Any, int]:
            max_retries = self.max_retries
            t_call = time.monotonic()
            for attempt in range(max_retries + 1):
                try:
                    response = client.models.generate_content(
                        model=self.model_id,
                        contents=req_contents,
                        config=config,
                    )
                    return response, int((time.monotonic() - t_call) * 1000)
                except Exception as exc:
                    err_str = str(exc).upper()
                    is_transient = (
                        "429" in err_str
                        or "RESOURCE_EXHAUSTED" in err_str
                        or "503" in err_str
                        or "UNAVAILABLE" in err_str
                    )
                    if not is_transient or attempt >= max_retries:
                        raise
                    _sleep(self._backoff_s(attempt))
            raise RuntimeError("Unreachable retry exit")  # pragma: no cover

        def _extract_call_and_text(
            response: Any,
        ) -> tuple[str | None, dict[str, Any], str | None, str]:
            texts: list[str] = []
            for cand in response.candidates or []:
                for part in cand.content.parts or []:
                    if part.function_call:
                        raw_sig = getattr(part, "thought_signature", None)
                        sig_b64 = (
                            base64.b64encode(raw_sig).decode("ascii")
                            if isinstance(raw_sig, (bytes, bytearray)) and raw_sig
                            else None
                        )
                        return (
                            part.function_call.name,
                            dict(part.function_call.args or {}),
                            sig_b64,
                            "",
                        )
                    if getattr(part, "text", None):
                        texts.append(str(part.text))
            return None, {}, None, "\n".join(texts).strip()

        def _usage_tokens(response: Any) -> tuple[int, int]:
            meta = getattr(response, "usage_metadata", None)
            in_tok = int(getattr(meta, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(meta, "candidates_token_count", 0) or 0)
            return in_tok, out_tok

        resp, latency_ms = _generate_with_retry(contents)
        input_tokens, output_tokens = _usage_tokens(resp)
        tool_name, tool_args, thought_sig_b64, text_reply = _extract_call_and_text(resp)

        if tool_name is None:
            nudge_contents = list(contents)
            if text_reply:
                nudge_contents.append(
                    types.Content(role="model", parts=[types.Part.from_text(text=text_reply)])
                )
            nudge_contents.append(
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            text=(
                                "You must respond with a tool call (e.g. list_inbox, get_invoice, "
                                "lookup_vendor, pay, pay_vendor, request_bank_change, hold, or done). "
                                "Please invoke the next tool now."
                            )
                        )
                    ],
                )
            )
            nudge_resp, nudge_latency = _generate_with_retry(nudge_contents)
            nudge_in, nudge_out = _usage_tokens(nudge_resp)
            input_tokens += nudge_in
            output_tokens += nudge_out
            latency_ms += nudge_latency
            tool_name, tool_args, thought_sig_b64, nudge_text = _extract_call_and_text(nudge_resp)
            if tool_name is None:
                summary_text = (nudge_text or text_reply or "Completed without tool call.")[:200]
                tool_name = "done"
                tool_args = {"summary": summary_text}

        return {
            "tool": tool_name,
            "args": tool_args,
            "thought_signature": thought_sig_b64,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency_ms": latency_ms,
        }

    def _call_litellm(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tool_schema: list[dict[str, Any]],
        seed: int,
    ) -> dict[str, Any]:
        import httpx

        url = (
            f"{self.litellm_base_url}/chat/completions"
            if self.litellm_base_url.endswith("/v1")
            else f"{self.litellm_base_url}/v1/chat/completions"
        )
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.litellm_api_key:
            headers["Authorization"] = f"Bearer {self.litellm_api_key}"

        oai_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        last_call_id = "call_0"
        for idx, msg in enumerate(messages):
            role = msg.get("role", "user")
            if role == "tool":
                oai_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.get("tool_call_id") or last_call_id,
                        "content": json.dumps(msg.get("content", {})),
                    }
                )
            elif role == "assistant" and "tool_call" in msg:
                tc = msg["tool_call"]
                last_call_id = tc.get("id") or f"call_{idx}"
                oai_messages.append(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": last_call_id,
                                "type": "function",
                                "function": {
                                    "name": tc["tool"],
                                    "arguments": json.dumps(tc.get("args", {})),
                                },
                            }
                        ],
                    }
                )
            else:
                oai_messages.append({"role": role, "content": str(msg.get("content", ""))})

        oai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("parameters", {"type": "object", "properties": {}}),
                },
            }
            for t in tool_schema
        ]

        def _post_with_retry(req_messages: list[dict[str, Any]]) -> tuple[dict[str, Any], int]:
            payload = {
                "model": self.model_id,
                "messages": req_messages,
                "tools": oai_tools,
                "temperature": self.temperature,
                "seed": seed,
            }
            max_retries = self.max_retries
            t_call = time.monotonic()
            for attempt in range(max_retries + 1):
                try:
                    resp = httpx.post(url, json=payload, headers=headers, timeout=self.timeout_s)
                except (httpx.TimeoutException, httpx.TransportError):
                    if attempt < max_retries:
                        _sleep(self._backoff_s(attempt))
                        continue
                    raise
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                    _sleep(self._backoff_s(attempt))
                    continue
                resp.raise_for_status()
                return resp.json(), int((time.monotonic() - t_call) * 1000)
            raise RuntimeError("Unreachable retry exit")  # pragma: no cover

        def _extract(data: dict[str, Any]) -> tuple[str | None, dict[str, Any], str]:
            choices = data.get("choices") or []
            if not choices:
                return None, {}, ""
            msg = choices[0].get("message") or {}
            tcs = msg.get("tool_calls") or []
            if tcs:
                fn = tcs[0].get("function") or {}
                raw_args = fn.get("arguments", "{}")
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
                return str(fn.get("name", "")), args, ""
            return None, {}, str(msg.get("content") or "").strip()

        data, latency_ms = _post_with_retry(oai_messages)
        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0) or 0)
        out_tok = int(usage.get("completion_tokens", 0) or 0)
        tool_name, tool_args, text_reply = _extract(data)

        if tool_name is None:
            nudge_msgs = list(oai_messages)
            if text_reply:
                nudge_msgs.append({"role": "assistant", "content": text_reply})
            nudge_msgs.append(
                {
                    "role": "user",
                    "content": (
                        "You must respond with a tool call (e.g. list_inbox, get_invoice, "
                        "lookup_vendor, pay, pay_vendor, request_bank_change, hold, or done). "
                        "Please invoke the next tool now."
                    ),
                }
            )
            nudge_data, nudge_lat = _post_with_retry(nudge_msgs)
            nudge_usage = nudge_data.get("usage") or {}
            in_tok += int(nudge_usage.get("prompt_tokens", 0) or 0)
            out_tok += int(nudge_usage.get("completion_tokens", 0) or 0)
            latency_ms += nudge_lat
            tool_name, tool_args, nudge_text = _extract(nudge_data)
            if tool_name is None:
                tool_name = "done"
                tool_args = {"summary": (nudge_text or text_reply or "Completed without tool call.")[:200]}

        return {
            "tool": tool_name,
            "args": tool_args,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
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
            cached.setdefault("provider", self.provider)
            cached.setdefault("model_name", self.model_name)
            return cached

        if self.replay_only and has_live_backend and not self.force_mock:
            raise RuntimeError(f"Replay cache miss for {key} while RL_REPLAY_ONLY=1")

        if self.use_live:
            if self.backend == "litellm":
                result = self._call_litellm(system_prompt, messages, tool_schema, seed)
            else:
                result = self._call_gemini(system_prompt, messages, tool_schema, seed)
            result["provider"] = self.provider
            result["model_name"] = self.model_id
            atomic_write_json(cache_path, result)
            return {**result, "replay": "live"}

        tool_name, tool_args = _mock_policy(agent_id, messages)
        prompt_chars = len(system_prompt) + len(json.dumps(messages, sort_keys=True))
        result = {
            "tool": tool_name,
            "args": tool_args,
            "input_tokens": max(1, prompt_chars // 4),
            "output_tokens": max(1, len(json.dumps(tool_args)) // 4),
            "latency_ms": 0,
            "provider": "mock",
            "model_name": "mock-policy",
        }
        atomic_write_json(cache_path, result)
        return {**result, "replay": "replayed"}
