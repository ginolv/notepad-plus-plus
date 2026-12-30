"""Darwin (macOS) service bundle.

Mostly reuses the POSIX implementations; the path service already handles
macOS's `~/Library/Application Support` convention internally.
"""
from __future__ import annotations

from .posix import create_services  # noqa: F401
