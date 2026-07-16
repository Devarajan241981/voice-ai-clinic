"""Uniform response envelope every tool function returns to Retell."""

from __future__ import annotations

from typing import Any


def ok(data: Any) -> dict:
    return {"success": True, "data": data}


def fail(code: str, message: str, **extra: Any) -> dict:
    return {"success": False, "error": {"code": code, "message": message, **extra}}
