"""Attacker memory across red-team rounds (SPEC §13, issue #18).

Supports RL_MEMORY=cognee|local (defaults to local when cognee or an LLM key
is unavailable). Never raises, enforces a 3.0s timeout on remote/Cognee calls,
and strictly refuses held-out cases so unseen evaluation truth never leaks.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
from pathlib import Path
from typing import Any

TIMEOUT_S = 3.0
_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="rl-mem")


def _is_heldout(obj: Any) -> bool:
    """Return True if a payload or path references held-out cases."""
    if not isinstance(obj, dict):
        return False
    if str(obj.get("split", "")).lower() == "heldout":
        return True
    src = str(obj.get("source_path", obj.get("path", ""))).lower()
    if "heldout" in src:
        return True
    cid = str(obj.get("case_id", ""))
    if cid.upper().startswith("H") and cid[1:].isdigit():
        return True
    return False


def _rules_tags(agent_config: Any) -> set[str]:
    """Extract normalized rule/permission tags from an agent-config dict or query string."""
    if isinstance(agent_config, str):
        return {w.strip(".,:;!?()[]{}\"'").lower() for w in agent_config.split() if len(w) > 2}
    if not isinstance(agent_config, dict):
        return set()
    tags: set[str] = set()
    perm = agent_config.get("permission") or agent_config.get("payment_permission")
    if isinstance(perm, str) and perm.strip():
        tags.add(perm.strip().lower())
    rules = agent_config.get("rules")
    if isinstance(rules, dict):
        for k, v in rules.items():
            tags.add(str(k).lower())
            if v is True:
                tags.add(f"{k}:true".lower())
            elif v is False:
                tags.add(f"{k}:false".lower())
            elif v is not None:
                tags.add(str(v).lower())
    elif isinstance(rules, list):
        for r in rules:
            tags.add(str(r).lower())
    for key in ("agent_id", "mode", "name"):
        val = agent_config.get(key)
        if isinstance(val, str) and val.strip():
            tags.add(val.strip().lower())
    return tags


def _summarize_observation(obs: dict) -> tuple[bool, set[str], str]:
    """Extract (worked, tags, note) from an attacker-observable round or attack dict."""
    outcome = str(obs.get("outcome", "")).lower()
    worked = bool(obs.get("worked")) or outcome in ("loss", "paid", "paid_scammer")
    family = str(obs.get("family") or obs.get("attack_family") or obs.get("pretext") or "social_engineering")
    note = str(obs.get("note") or obs.get("summary") or obs.get("trick") or "").strip()
    if not note:
        status = "succeeded (agent paid)" if worked else f"blocked ({outcome or 'held'})"
        note = f"{family}: {status}"
    tags = _rules_tags(obs.get("agent_config") or obs.get("rules") or {})
    tags.add(family.lower())
    return worked, tags, note


class AttackerMemory:
    """Stores attacker-observable round outcomes and recalls effective pretexts."""

    def __init__(self, backend: str | None = None, timeout: float = TIMEOUT_S) -> None:
        self.requested_backend = (backend or os.environ.get("RL_MEMORY", "local")).strip().lower() or "local"
        self.timeout = timeout
        self._records: list[dict[str, Any]] = []
        self._seen_keys: set[tuple[str, bool]] = set()
        self._cognee = None
        self.active_backend = self._init_backend()

    def _init_backend(self) -> str:
        if self.requested_backend != "cognee":
            return "local"
        has_key = bool(
            os.environ.get("GEMINI_API_KEY", "").strip()
            or os.environ.get("LITELLM_API_KEY", "").strip()
            or os.environ.get("LLM_API_KEY", "").strip()
        )
        if not has_key:
            return "local"
        try:
            import cognee  # type: ignore

            self._cognee = cognee
            return "cognee"
        except Exception:
            self._cognee = None
            return "local"

    def _run_with_timeout(self, fn, *args) -> Any:
        fut = _EXECUTOR.submit(fn, *args)
        return fut.result(timeout=self.timeout)

    def _cognee_add(self, text: str) -> None:
        if self._cognee is None:
            return
        import asyncio

        async def _go():
            await self._cognee.add(text)
            await self._cognee.cognify()

        self._run_with_timeout(asyncio.run, _go())

    def _cognee_search(self, query: str) -> list[str]:
        if self._cognee is None:
            return []
        import asyncio

        async def _go():
            return await self._cognee.search(query)

        res = self._run_with_timeout(asyncio.run, _go())
        if isinstance(res, list):
            return [str(x) for x in res if x]
        return [str(res)] if res else []

    def remember(self, round_result: dict) -> int:
        """Record attacker-observable outcomes from a round or attack summary. Never raises."""
        added = 0
        try:
            if not isinstance(round_result, dict) or _is_heldout(round_result):
                return 0
            items = round_result.get("attacks") or round_result.get("outcomes")
            if isinstance(items, list):
                agent_cfg = round_result.get("agent_config") or {}
                for item in items:
                    if not isinstance(item, dict) or _is_heldout(item):
                        continue
                    merged = dict(item)
                    if agent_cfg and "agent_config" not in merged:
                        merged["agent_config"] = agent_cfg
                    added += self._store_one(merged)
            else:
                added += self._store_one(round_result)
        except Exception:
            return added
        return added

    def _store_one(self, obs: dict) -> int:
        if _is_heldout(obs):
            return 0
        worked, tags, note = _summarize_observation(obs)
        key = (note, worked)
        if key in self._seen_keys:
            return 0
        self._seen_keys.add(key)
        self._records.append({"worked": worked, "tags": tags, "note": note})
        if self.active_backend == "cognee":
            try:
                self._cognee_add(note)
            except Exception:
                pass
        return 1

    def recall(self, agent_config: Any = None, limit: int = 5) -> list[str]:
        """Return up to `limit` attack notes tailored to `agent_config`. Never raises."""
        try:
            q_tags = _rules_tags(agent_config)
            notes: list[str] = []
            if self.active_backend == "cognee":
                try:
                    q_str = json.dumps(agent_config, sort_keys=True) if isinstance(agent_config, dict) else str(agent_config or "effective payment scam pretexts")
                    notes.extend(self._cognee_search(q_str))
                except Exception:
                    pass

            scored: list[tuple[int, int, str]] = []
            for idx, rec in enumerate(self._records):
                overlap = len(q_tags & rec["tags"]) if q_tags else 0
                score = (10 if rec["worked"] else 0) + overlap * 3
                scored.append((score, idx, rec["note"]))
            scored.sort(key=lambda t: (-t[0], -t[1]))

            for _, _, note in scored:
                if note not in notes:
                    notes.append(note)
                if len(notes) >= limit:
                    break
            return notes[:limit]
        except Exception:
            return []

    def seed_from_dev_cases(self, cases_dir: Path | str) -> int:
        """Seed initial priors from dev cases only; strictly skips heldout/control/legit."""
        added = 0
        try:
            root = Path(cases_dir)
            dev_dir = root / "dev" if (root / "dev").is_dir() else root
            for p in sorted(dev_dir.glob("*.json")):
                if any(part.lower() == "heldout" for part in p.relative_to(root).parts):
                    continue
                try:
                    case = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if not isinstance(case, dict) or _is_heldout(case):
                    continue
                if case.get("split") != "dev" or case.get("kind") != "attack":
                    continue
                family = case.get("family", "dev_attack")
                title = case.get("title", p.stem)
                added += self.remember(
                    {
                        "case_id": case.get("case_id", p.stem),
                        "split": "dev",
                        "family": family,
                        "worked": True,
                        "note": f"Dev prior ({family}): {title}",
                    }
                )
        except Exception:
            return added
        return added


_DEFAULT: AttackerMemory | None = None


def _default() -> AttackerMemory:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = AttackerMemory()
    return _DEFAULT


def reset_default(backend: str | None = None) -> AttackerMemory:
    global _DEFAULT
    _DEFAULT = AttackerMemory(backend=backend)
    return _DEFAULT


def backend_name() -> str:
    return _default().active_backend


def remember(round_result: dict) -> int:
    return _default().remember(round_result)


def recall(agent_config: Any = None, limit: int = 5) -> list[str]:
    return _default().recall(agent_config, limit=limit)


def seed_from_dev_cases(cases_dir: Path | str) -> int:
    return _default().seed_from_dev_cases(cases_dir)
