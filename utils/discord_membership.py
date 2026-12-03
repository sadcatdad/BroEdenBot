"""Validate Discord guild-member data before it reaches permission checks."""
from __future__ import annotations

from typing import Any


def discord_id(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 20 and value.isascii() and value.isdecimal() and int(value) > 0


def validate_member(value: object, user_id: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("Invalid Discord member")
    user = value.get("user")
    roles = value.get("roles")
    if (not isinstance(user, dict) or not discord_id(user.get("id")) or user["id"] != user_id
            or not isinstance(roles, list) or not all(discord_id(role) for role in roles)
            or not isinstance(value.get("pending", False), bool)
            or not isinstance(user.get("bot", False), bool)):
        raise ValueError("Invalid Discord member")
    return value
