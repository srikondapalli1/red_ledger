"""Schema validation, atomic JSON persistence, and UTC timestamp helpers."""

from __future__ import annotations

import functools
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = ROOT / "contracts" / "schemas"


@functools.lru_cache(maxsize=1)
def _load_schema_registry() -> tuple[dict[str, dict[str, Any]], Registry]:
    """Load all JSON schemas from contracts/schemas into a referencing Registry."""
    schemas_by_name: dict[str, dict[str, Any]] = {}
    resources: list[tuple[str, Resource]] = []

    for path in sorted(SCHEMAS_DIR.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        schema_id = schema.get("$id")
        if not schema_id:
            raise ValueError(f"Schema missing $id: {path}")
        name = path.name.removesuffix(".schema.json")
        schemas_by_name[name] = schema
        resources.append((schema_id, Resource.from_contents(schema)))

    registry = Registry().with_resources(resources)
    return schemas_by_name, registry


def validate_payload(schema_name: str, payload: dict[str, Any]) -> None:
    """Validate payload against a named schema using Draft 2020-12."""
    schemas_by_name, registry = _load_schema_registry()
    key = schema_name.removesuffix(".schema.json").split("/", 1)[0]
    if key not in schemas_by_name:
        raise KeyError(f"Unknown schema {schema_name!r}; available: {sorted(schemas_by_name)}")
    validator = Draft202012Validator(schemas_by_name[key], registry=registry)
    validator.validate(payload)


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write JSON data to path via a temp file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def utc_now() -> str:
    """Return current UTC timestamp formatted as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
