"""Small deterministic helpers: canonical JSON and content hashes."""

from __future__ import annotations

import hashlib
import inspect
import json
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any


def _normalize(value: Any) -> Any:
    """Make a value canonical without relying on process-dependent reprs."""
    if isinstance(value, (set, frozenset)):
        normalized = [_normalize(item) for item in value]
        return sorted(
            normalized,
            key=lambda item: json.dumps(item, sort_keys=True, default=str),
        )
    if isinstance(value, Mapping):
        return {str(key): _normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def canonical_json(obj: Any) -> str:
    """Stable JSON: sorted keys, deterministic sets, no insignificant whitespace."""
    return json.dumps(
        _normalize(obj),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_id(*parts: Any, length: int = 24) -> str:
    """A deterministic, readable-enough identifier from arbitrary parts."""
    return sha256_text("|".join(str(p) for p in parts))[:length]


def _safe_repr(value: Any) -> str:
    try:
        text = repr(value)
    except Exception:
        text = f"<unrepr {type(value).__name__}>"
    # Memory addresses make identities unstable across processes; normalise.
    return text.replace(hex(id(value)), "<id>") if isinstance(value, object) else text


def callable_fingerprint(fn: Any) -> str:
    """Stable fingerprint for a parser or callable model.

    Includes module, qualified name, source (when available), bytecode,
    constants, defaults, and closure values. It is a snapshot of static
    identity; it cannot see mutable global state or external services.
    """
    target = fn
    code = getattr(target, "__code__", None)
    try:
        source = inspect.getsource(target)
    except Exception:
        source = None
    closure = []
    if getattr(target, "__closure__", None):
        for cell in target.__closure__:
            try:
                closure.append(_safe_repr(cell.cell_contents))
            except Exception:
                closure.append("<empty>")
    body: dict[str, Any] = {
        "module": getattr(target, "__module__", type(target).__module__),
        "qualname": getattr(target, "__qualname__", getattr(target, "__name__", type(target).__qualname__)),
        "source": source,
        "bytecode": code.co_code.hex() if code is not None else None,
        "consts": _safe_repr(code.co_consts) if code is not None else None,
        "names": _safe_repr(code.co_names) if code is not None else None,
        "defaults": _safe_repr(getattr(target, "__defaults__", None)),
        "kwdefaults": _safe_repr(getattr(target, "__kwdefaults__", None)),
        "closure": closure,
    }
    return sha256_text(canonical_json(body))
