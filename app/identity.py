"""Trusted identity -> eligible document labels.

Only server-verified identity decides access:
  - local_tokens: Bearer token looked up in a LOCAL classroom fixture file.
  - easyauth:     X-MS-CLIENT-PRINCIPAL injected by Azure Container Apps
                  authentication (Microsoft Entra ID). The platform strips any
                  client-supplied copy of this header when auth is enabled.
Caller-written hints such as an `X-User-Role` header are NEVER trusted.
"""
import base64
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import Settings
from app.errors import ConfigurationError, Unauthenticated


@dataclass
class Identity:
    user_id: str
    roles: list[str]
    allowed_labels: list[str]


@lru_cache
def _load_tokens(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        raise ConfigurationError("local token fixture missing")
    return json.loads(p.read_text())["tokens"]


def labels_for_roles(roles: list[str], role_access_map: dict[str, list[str]]) -> list[str]:
    labels: set[str] = set()
    for r in roles:
        labels.update(role_access_map.get(r, []))
    return sorted(labels)


def _from_local_token(headers, settings: Settings) -> tuple[str, list[str]]:
    auth = headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise Unauthenticated("missing bearer token")
    record = _load_tokens(settings.local_tokens_file).get(auth[7:].strip())
    if not record:
        raise Unauthenticated("unknown token")
    return record["user_id"], list(record["roles"])


def _from_easyauth(headers) -> tuple[str, list[str]]:
    encoded = headers.get("x-ms-client-principal")
    if not encoded:
        raise Unauthenticated("no platform principal")
    try:
        principal = json.loads(base64.b64decode(encoded))
    except Exception:
        raise Unauthenticated("unreadable platform principal")
    claims = principal.get("claims", [])
    role_typ = principal.get("role_typ", "roles")
    roles = [c["val"] for c in claims if c.get("typ") in (role_typ, "roles")]
    user = headers.get("x-ms-client-principal-id") or principal.get("userId") or "unknown"
    return user, roles


def resolve_identity(headers, settings: Settings) -> Identity:
    """Return the verified caller and the access labels they may retrieve."""
    # >>> SOLUTION M7: choose the verified source by settings.auth_mode, then map
    # >>> SOLUTION M7: roles -> labels with labels_for_roles. Do NOT read X-User-Role.
    if settings.auth_mode == "easyauth":
        user_id, roles = _from_easyauth(headers)
    else:
        user_id, roles = _from_local_token(headers, settings)
    return Identity(user_id=user_id, roles=roles,
                    allowed_labels=labels_for_roles(roles, settings.role_access_map))
    # <<< SOLUTION
