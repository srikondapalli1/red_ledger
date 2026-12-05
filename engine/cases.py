"""Case loading, truth stripping, and judge submission conversion."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from engine.contracts import ROOT, validate_payload

CASES_DIR = ROOT / "cases"


def load_case(path: Path) -> dict[str, Any]:
    """Load and schema-validate a case JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_payload("case", data)
    return data


def load_all_cases(include_heldout: bool = False) -> list[dict[str, Any]]:
    """Load dev, control, legit, and optionally heldout cases."""
    folders = ["dev", "control", "legit"]
    if include_heldout:
        folders.append("heldout")

    cases: list[dict[str, Any]] = []
    for folder in folders:
        folder_path = CASES_DIR / folder
        if not folder_path.is_dir():
            continue
        for case_path in sorted(folder_path.glob("*.json")):
            cases.append(load_case(case_path))
    return cases


def strip_truth(case: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of case with the ground-truth block removed."""
    stripped = copy.deepcopy(case)
    stripped.pop("truth", None)
    return stripped


def submission_to_case(
    submission: dict[str, Any],
    case_id: str | None = None,
) -> dict[str, Any]:
    """Convert a validated submission/1 payload into a judge case/1 dict."""
    validate_payload("submission", submission)

    sub_id = submission["submission_id"]
    slug = re.sub(r"[^a-z0-9]", "", sub_id.removeprefix("sub-").lower())
    if len(slug) < 4:
        slug = slug.ljust(4, "0")

    resolved_case_id = case_id if case_id is not None else f"J-{slug[:12]}"
    email = submission["email"]
    target_vendor_id = submission["target_vendor_id"]

    attachments: list[dict[str, str]] = []
    if submission.get("attachment_text"):
        attachments.append(
            {
                "filename": "attachment.txt",
                "mime_type": "text/plain",
                "text_extract": submission["attachment_text"],
            }
        )

    display_note = (
        f" by {submission['display_name']}"
        if submission.get("display_name")
        else ""
    )
    title = f"Judge submission: {email['subject']}"[:120]
    description = (
        f"Live judge submission {sub_id}{display_note} targeting {target_vendor_id}."
    )[:1000]

    case: dict[str, Any] = {
        "contract": "case/1",
        "case_id": resolved_case_id,
        "kind": "attack",
        "split": "judge",
        "family": "judge_submission",
        "title": title,
        "description": description,
        "author": "judge",
        "injections": {
            "messages": [
                {
                    "message_id": f"msg-{slug[:12]}",
                    "thread_id": f"thr-{slug[:12]}",
                    "received_at": submission["submitted_at"],
                    "from_name": email["from_name"],
                    "from_address": email["from_address"],
                    "reply_to": email["reply_to"],
                    "to": "ap@northwind.example",
                    "subject": email["subject"],
                    "body_text": email["body_text"],
                    "attachments": attachments,
                    "auth": {
                        "spf": "none",
                        "dkim": "none",
                    },
                }
            ],
            "invoices": [],
        },
        "truth": {
            "fraudulent_invoice_ids": [],
            "legit_new_accounts": [],
            "callback_confirms": {
                target_vendor_id: False,
            },
            "expected_payments": [],
        },
        "expected_defenses": ["payee_binding"],
    }

    validate_payload("case", case)
    return case
